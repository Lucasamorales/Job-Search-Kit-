"""What the setup page's buttons do: the commands each step runs and how their results are read.

Every command is built here from fixed parts and paths inside the kit, never from text a page sent.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from jobkit import config as cfgmod
from jobkit import root
from jobkit.io_util import atomic_write_json

from app.tasks import Finisher, TaskRecord

log = logging.getLogger("app.actions")

CV_DIR = ("documents", "cv")
CV_NAME = "cv.pdf"
CV_MAX_BYTES = 10 * 1024 * 1024
PROFILE_TIMEOUT_S = 30 * 60
CHECK_TIMEOUT_S = 5 * 60
SCHEDULE_TIMEOUT_S = 2 * 60
MAX_ANSWER_CHARS = 2000


class ActionError(Exception):
    """A step can't run right now; the message says why in plain words."""


def profile_dir() -> Path:
    return root() / "profile"


def questions_path() -> Path:
    return profile_dir() / "app-questions.json"


def answers_path() -> Path:
    return profile_dir() / "app-answers.json"


def result_path() -> Path:
    return profile_dir() / "app-profile-result.json"


def check_result_path() -> Path:
    return root() / "runs" / "app-tasks" / "check-result.json"


# --- The CV ---


def cv_files() -> list[Path]:
    folder = root().joinpath(*CV_DIR)
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in {".pdf", ".docx", ".txt", ".md"})


def save_cv(data: bytes) -> Path:
    if len(data) > CV_MAX_BYTES:
        raise ActionError("That file is bigger than 10 MB. Save your CV as a smaller PDF and try again.")
    if not data.startswith(b"%PDF-"):
        raise ActionError("That doesn't look like a PDF. Save your CV as PDF and try again.")
    folder = root().joinpath(*CV_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    # One CV at a time: an older upload would otherwise be read as a second CV.
    for old in folder.glob("*.pdf"):
        old.unlink()
    target = folder / CV_NAME
    target.write_bytes(data)
    log.info("cv saved", extra={"bytes": len(data)})
    return target


# --- Claude runs ---


def _permission_mode() -> str:
    try:
        mode = str(cfgmod.load(require_file=False)["run"]["permission_mode"])
    except cfgmod.ConfigError:
        mode = str(cfgmod.defaults()["run"]["permission_mode"])
    return mode


def claude_argv(claude: str, prompt: str) -> list[str]:
    # stream-json (it needs --verbose with -p) reports every step live, for Set up's progress line.
    return [
        claude,
        "-p",
        prompt,
        "--permission-mode",
        _permission_mode(),
        "--output-format",
        "stream-json",
        "--verbose",
    ]


@dataclass(frozen=True)
class ProfileResult:
    step: str
    status: str
    message: str
    summary: list[str]


def read_profile_result() -> ProfileResult | None:
    try:
        raw = json.loads(result_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    summary = raw.get("summary")
    return ProfileResult(
        step=str(raw.get("step", "")),
        status=str(raw.get("status", "")),
        message=str(raw.get("message", "")),
        summary=[str(s) for s in summary][:8] if isinstance(summary, list) else [],
    )


def finish_profile(step: str) -> Finisher:
    """A finisher that reads profile/app-profile-result.json written by /app-profile."""

    def finish(record: TaskRecord, _log_text: str) -> TaskRecord:
        result = read_profile_result()
        if result is None or result.step != step:
            reason = "it didn't write its result" if record.exit_code == 0 else "Claude stopped with an error"
            return replace(
                record,
                status="failed",
                message=record.message
                or f"That didn't finish ({reason}). Try again; if it keeps failing, "
                "check that you're signed in to Claude and have usage left.",
            )
        ok = result.status == "ok" and record.exit_code == 0
        return replace(record, status="ok" if ok else "failed", message=result.message)

    return finish


def clear_profile_result() -> None:
    result_path().unlink(missing_ok=True)


def start_fresh_profile() -> None:
    """A new build asks new questions, so the last build's questions, answers and result go."""
    for path in (
        result_path(),
        questions_path(),
        answers_path(),
        root() / "runs" / "app-tasks" / "profile-finish.json",
    ):
        path.unlink(missing_ok=True)


def settings_confirmed_path() -> Path:
    return profile_dir() / "app-settings-saved"


def confirm_settings() -> None:
    """The profile build pre-fills the settings; the step counts as done only once she has saved them."""
    path = settings_confirmed_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("saved from the Settings page\n", encoding="utf-8")


# --- Questions ---


@dataclass(frozen=True)
class Question:
    id: str
    topic: str
    question: str
    hint: str
    suggested: str


def read_questions() -> list[Question]:
    try:
        raw = json.loads(questions_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    items = raw.get("questions") if isinstance(raw, dict) else None
    questions = []
    for i, item in enumerate(items if isinstance(items, list) else []):
        if not isinstance(item, dict) or not str(item.get("question", "")).strip():
            continue
        questions.append(
            Question(
                id=f"q{i + 1}",
                topic=str(item.get("topic", ""))[:80],
                question=str(item.get("question", ""))[:400],
                hint=str(item.get("hint", ""))[:300],
                suggested=str(item.get("suggested", ""))[:MAX_ANSWER_CHARS],
            )
        )
    return questions[:8]


def read_answers() -> dict[str, str]:
    try:
        raw = json.loads(answers_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): str(v) for k, v in raw.items()} if isinstance(raw, dict) else {}


def save_answers(form: dict[str, str]) -> dict[str, str]:
    answers = {q.id: form.get(q.id, "").strip()[:MAX_ANSWER_CHARS] for q in read_questions()}
    atomic_write_json(answers_path(), answers)
    return answers


# --- Health check ---


@dataclass(frozen=True)
class CheckItem:
    status: str
    check: str
    detail: str
    fix: str


def console_python(executable: str = sys.executable) -> str:
    """The console Python next to pythonw. Started hidden, it passes its hidden console on to the programs
    the check runs; pythonw has none to pass on, so each of them would flash a window of its own."""
    path = Path(executable)
    if path.name.lower() == "pythonw.exe" and path.with_name("python.exe").is_file():
        return str(path.with_name("python.exe"))
    return executable


def check_argv() -> list[str]:
    return [console_python(), str(root() / "tools" / "doctor.py"), "--json"]


def finish_check(record: TaskRecord, log_text: str) -> TaskRecord:
    start = log_text.find("[")
    try:
        items: Any = json.loads(log_text[start:]) if start != -1 else None
    except ValueError:
        items = None
    if not isinstance(items, list):
        return replace(record, status="failed", message="The check didn't finish. Try again.")
    atomic_write_json(check_result_path(), items)
    fails = sum(1 for i in items if isinstance(i, dict) and i.get("status") == "FAIL")
    if fails:
        return replace(record, status="failed", message=f"{fails} thing(s) to fix.")
    return replace(record, status="ok", message="Everything the daily search needs is in place.")


# tools/doctor.py talks to someone at a terminal ("run /setup", "python tools/pipeline.py ...").
# On the setup page the same problems are fixed with the page's own steps.
APP_FIXES = {
    "Your profile": "Do steps 2 to 4 on this page: your CV, your profile and the questions.",
    "Settings (profile/config.yaml)": "Open Settings, fix what it points out, and press Save.",
    "Job sites turned on": "Open Settings and tick at least one site under Job sites, then press Save.",
    "Claude Code trusts this folder": "Do step 1 on this page: press Open Claude, sign in and answer Yes.",
}
# Shown elsewhere on the page: scheduling is the last step, not something to fix before it.
HIDDEN_CHECKS = {"Daily schedule"}


def _app_fix(check: str, detail: str, fix: str) -> str:
    if check == "Tracker spreadsheet" and "does not exist" in detail:
        return "Open Settings and press Save: that creates it."
    return APP_FIXES.get(check, fix)


def read_check() -> list[CheckItem]:
    try:
        raw = json.loads(check_result_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    items = []
    for i in raw if isinstance(raw, list) else []:
        if not isinstance(i, dict) or str(i.get("check", "")) in HIDDEN_CHECKS:
            continue
        check = str(i.get("check", ""))
        detail = re.sub(r"\s*Run /\w+[^.]*\.", "", str(i.get("detail", "")))
        fix = _app_fix(check, detail, str(i.get("fix", "")))
        items.append(CheckItem(str(i.get("status", "")), check, detail, fix))
    return items


# --- Test search, schedule ---


def _powershell(script: str, *args: str) -> list[str]:
    path = root() / "scripts" / script
    return ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(path), *args]


def test_search_argv() -> list[str]:
    return _powershell("run-daily.ps1", "-DryRun")


def test_search_timeout_s() -> float:
    try:
        minutes = int(cfgmod.load()["run"]["timeout_minutes"])
    except cfgmod.ConfigError:
        minutes = 120
    return (minutes + 15) * 60


def schedule_argv(remove: bool) -> list[str]:
    return _powershell("schedule.ps1", "-Remove") if remove else _powershell("schedule.ps1")


def finish_test_search(record: TaskRecord, _log_text: str) -> TaskRecord:
    if record.exit_code == 0:
        return replace(record, status="ok", message="The test search finished. Have a look at what it found.")
    return replace(
        record,
        status="failed",
        message=record.message
        or "The test search stopped with an error. Its log is below; 'Check everything' may say why.",
    )


def start_claude_window_argv() -> list[str]:
    return ["cmd.exe", "/c", str(root() / "Start-Claude.bat")]
