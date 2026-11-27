"""Check that everything the daily search needs is installed, set up and safe.

  python tools/doctor.py            quick checks (a few seconds)
  python tools/doctor.py --live     also starts a tiny Claude session to confirm which email tools it can see
  python tools/doctor.py --json     machine-readable output

Exit code 0 when nothing is marked FAIL.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from jobkit import config as cfgmod
from jobkit import (
    envpaths,
    io_util,
    root,
    safety,
)

TASK_NAME = "Job Search Kit - daily run"
results: list[dict[str, str]] = []


def add(status: str, name: str, detail: str = "", fix: str = "") -> None:
    results.append({"status": status, "check": name, "detail": detail, "fix": fix})


def run(cmd: list[str], timeout: int = 30, cwd: Path | None = None) -> tuple[int, str]:
    try:
        p = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, cwd=cwd
        )
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)


INSTALL_FIX = "Run Install.bat in the project folder again."


def check_programs() -> None:
    add("OK", "Python", sys.version.split()[0])
    for mod, label, required in (
        ("openpyxl", "Excel support (openpyxl)", True),
        ("yaml", "Settings reader (PyYAML)", True),
        ("pypdf", "PDF text check (pypdf)", False),
        ("fastapi", "Dashboard web framework (fastapi)", False),
        ("uvicorn", "Dashboard server (uvicorn)", False),
        ("multipart", "Dashboard forms (python-multipart)", False),
    ):
        try:
            __import__(mod)
            add("OK", label)
        except ImportError:
            add("FAIL" if required else "WARN", label, "not installed", INSTALL_FIX)
    for prog, label, required in (
        ("git", "Git", True),
        ("bun", "Bun (job-site tools)", True),
        ("lualatex", "LaTeX: lualatex (CVs)", True),
        ("xelatex", "LaTeX: xelatex (cover letters)", True),
        ("claude", "Claude Code", True),
    ):
        path = envpaths.find(prog)
        if path:
            add("OK", label, path)
        else:
            add("FAIL" if required else "WARN", label, "not found", INSTALL_FIX)
    claude = envpaths.find("claude")
    if claude:
        code, text = run([claude, "--version"], timeout=60)
        if code == 0:
            add("OK", "Claude Code version", text.strip().splitlines()[0] if text.strip() else "")


def check_portals() -> None:
    enabled, missing_deps = [], []
    for skill in sorted((root() / ".agents" / "skills").glob("*/SKILL.md")):
        text = skill.read_text(encoding="utf-8")
        m = re.search(r"^enabled:\s*(true|false)", text, re.M)
        if m and m.group(1) == "true":
            enabled.append(skill.parent.name)
            if not (skill.parent / "cli" / "node_modules").exists():
                missing_deps.append(skill.parent.name)
    if enabled:
        add("OK", "Job sites turned on", ", ".join(enabled))
    else:
        add(
            "WARN",
            "Job sites turned on",
            "none (searches will use web search only)",
            "Run /preferences sites",
        )
    if missing_deps:
        add("WARN", "Job-site tools installed", "not installed yet: " + ", ".join(missing_deps), INSTALL_FIX)


def check_profile_and_config() -> dict[str, Any] | None:
    claude_md = (root() / "CLAUDE.md").read_text(encoding="utf-8")
    if "[YOUR_NAME]" in claude_md:
        add("FAIL", "Your profile", "not set up yet", "Open Claude in this folder and run /setup")
    else:
        add("OK", "Your profile", "CLAUDE.md and the profile files are filled in")
    try:
        cfg = cfgmod.load()
    except cfgmod.ConfigError as exc:
        add("FAIL", "Settings (profile/config.yaml)", str(exc).replace("\n", " "), "Run /preferences")
        return None
    add(
        "OK",
        "Settings (profile/config.yaml)",
        f"mode: {cfg['run']['mode']}, runs daily at {cfg['run']['time']}",
    )
    if cfg["run"]["mode"] == "dry_run":
        add(
            "INFO",
            "Practice mode is on",
            "runs search and score only, no drafts yet",
            "When you're happy with what it finds: /preferences mode",
        )
    path = cfgmod.tracker_path(cfg)
    if cfg["tracker"]["backend"] == "excel":
        if not path.exists():
            add(
                "WARN",
                "Tracker spreadsheet",
                f"{path} does not exist yet",
                "python tools/pipeline.py init-tracker",
            )
        else:
            try:
                with open(path, "r+b"):
                    pass
                add("OK", "Tracker spreadsheet", str(path))
            except PermissionError:
                add(
                    "WARN",
                    "Tracker spreadsheet",
                    f"{path} is open in another program right now",
                    "Close it before the daily run so it can be updated",
                )
    else:
        add("OK", "Tracker (CSV)", str(path))
    return cfg


def check_trust() -> None:
    cfg_file = Path.home() / ".claude.json"
    try:
        data = json.loads(cfg_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        add(
            "WARN",
            "Claude Code trusts this folder",
            "could not read ~/.claude.json",
            "Run Start-Claude.bat once and accept the 'trust this folder' question",
        )
        return
    projects = data.get("projects") or {}
    keys = {str(root()), root().as_posix(), str(root()).replace("\\", "/")}
    trusted = any((projects.get(k) or {}).get("hasTrustDialogAccepted") for k in keys)
    if trusted:
        add("OK", "Claude Code trusts this folder")
    else:
        add(
            "FAIL",
            "Claude Code trusts this folder",
            "not yet: the daily run would ignore the project's permission list",
            "Double-click Start-Claude.bat once and answer yes to 'Do you trust the files in this folder?'",
        )


def check_schedule() -> None:
    if os.name != "nt":
        add("INFO", "Daily schedule", "automatic scheduling is set up on Windows only")
        return
    code, text = run(["schtasks", "/Query", "/TN", TASK_NAME, "/FO", "LIST"], timeout=20)
    if code == 0:
        nxt = re.search(r"Next Run Time:\s*(.+)", text)
        add("OK", "Daily schedule", f"next run: {nxt.group(1).strip()}" if nxt else "scheduled")
    else:
        add(
            "WARN",
            "Daily schedule",
            "not scheduled yet",
            "When the test searches look right, press 'Start every day' on the app's Set up page",
        )
    logs = sorted((root() / "runs" / "logs").glob("*.log"))
    if logs:
        add("INFO", "Last run log", str(logs[-1]))


def check_safety(live: bool) -> None:
    problems = safety.check_settings()
    if problems:
        add(
            "FAIL",
            "Email can only be read",
            "; ".join(problems),
            "Restore .claude/settings.json from the download",
        )
    else:
        add(
            "OK",
            "Email can only be read",
            "every Gmail send/reply/draft/delete/label tool is blocked in the project settings",
        )
    if not live:
        return
    claude = envpaths.find("claude")
    if not claude:
        return
    prompt = (
        'Do not call any tool except ToolSearch. Run ToolSearch with query "gmail" and max_results 60, '
        "then print every tool name you can see that starts with mcp__claude_ai_Gmail__, one per line, "
        "then print the line END."
    )
    code, text = run(
        [claude, "-p", prompt, "--model", "haiku", "--permission-mode", "auto"], timeout=240, cwd=root()
    )
    names = re.findall(r"mcp__claude_ai_Gmail__[a-z_]+", text)
    if code != 0 or "END" not in text:
        add(
            "WARN",
            "Live email-tool check",
            "could not run a test session: " + text.strip()[:200],
            "Make sure Claude Code is signed in (Start-Claude.bat)",
        )
        return
    if not names:
        add(
            "INFO",
            "Live email-tool check",
            "Gmail is not connected for Claude Code (fine if the email check is off)",
            "To use it: claude.ai > Settings > Connectors > Gmail",
        )
        return
    verdict = safety.classify_live(names)
    if verdict["ok"]:
        add("OK", "Live email-tool check", "a test session sees only: " + ", ".join(verdict["visible"]))
    else:
        bad = verdict["write_tools_visible"] + verdict["unknown_tools_visible"]
        add(
            "FAIL",
            "Live email-tool check",
            "a test session can see: " + ", ".join(bad),
            "Do not schedule runs until this is fixed; restore .claude/settings.json from the download",
        )


def main() -> int:
    io_util.utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    check_programs()
    check_portals()
    check_profile_and_config()
    check_trust()
    check_schedule()
    check_safety(a.live)
    if a.json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    else:
        icon = {"OK": "[ok]  ", "WARN": "[!]   ", "FAIL": "[FIX] ", "INFO": "[i]   "}
        for r in results:
            line = f"{icon[r['status']]}{r['check']}"
            if r["detail"]:
                line += f": {r['detail']}"
            print(line)
            if r["fix"] and r["status"] in ("WARN", "FAIL", "INFO"):
                print(f"        -> {r['fix']}")
        fails = sum(r["status"] == "FAIL" for r in results)
        print("\nAll set." if not fails else f"\n{fails} thing(s) to fix before the daily run.")
    return 1 if any(r["status"] == "FAIL" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
