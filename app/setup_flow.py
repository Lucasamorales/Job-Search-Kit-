"""Where the user is in setting up the kit, worked out from the files and the computer every time.

Nothing here is stored: a step is done because its result exists (a CV in documents/cv, a filled-in
profile, valid settings, a scheduled task), so the page stays right however the user got there.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from jobkit import config as cfgmod

from app import actions, data
from app.system import System
from app.tasks import TaskManager, TaskRecord

State = Literal["done", "current", "todo"]


@dataclass
class Step:
    key: str
    title: str
    done: bool
    state: State = "todo"
    task: TaskRecord | None = None
    info: dict[str, Any] = field(default_factory=dict)
    number: int = 0
    # Why this step's button can't be pressed yet, and the step to go to first.
    blocked: str | None = None
    blocked_by: str | None = None


@dataclass
class Flow:
    steps: list[Step]
    trusted: bool
    demo: bool
    busy: TaskRecord | None

    @property
    def complete(self) -> bool:
        return all(s.done for s in self.steps)

    @property
    def current(self) -> Step | None:
        return next((s for s in self.steps if s.state == "current"), None)

    def step(self, key: str) -> Step:
        return next(s for s in self.steps if s.key == key)

    def as_json(self) -> dict[str, Any]:
        return {
            "complete": self.complete,
            "current": self.current.key if self.current else None,
            "demo": self.demo,
            "busy": self.busy.kind if self.busy else None,
            "steps": [
                {
                    "key": s.key,
                    "title": s.title,
                    "state": s.state,
                    "done": s.done,
                    "task": s.task.status if s.task else None,
                }
                for s in self.steps
            ],
        }


profile_ready = data.profile_ready


def settings_state() -> tuple[dict[str, Any] | None, str | None]:
    try:
        return cfgmod.load(), None
    except cfgmod.ConfigError as exc:
        return None, str(exc)


def _test_search_done(tasks: TaskManager) -> bool:
    record = tasks.get("test-search")
    if record and record.status == "ok":
        return True
    return any(r.mode == "dry_run" and r.status in ("ok", "partial") for r in data.recent_runs(30))


# The step each background task belongs to.
STEP_OF_TASK = {
    "profile-build": "profile",
    "profile-finish": "questions",
    "check": "check",
    "test-search": "test",
    "schedule": "daily",
    "unschedule": "daily",
}
# Steps whose button starts Claude, which needs the folder trusted (step 1).
NEEDS_CLAUDE = ("profile", "questions", "test", "daily")
# Steps whose button waits while another step's work runs (only one runs at a time).
HAS_BUTTON = ("profile", "questions", "check", "test", "daily")


def _block(steps: list[Step], busy: TaskRecord | None, trusted: bool) -> None:
    by_key = {s.key: s for s in steps}
    running = by_key.get(STEP_OF_TASK.get(busy.kind, "")) if busy else None
    for s in steps:
        if s.key not in HAS_BUTTON:
            continue
        if running is not None and running is not s:
            s.blocked = f"Wait for step {running.number}, “{running.title}”, to finish."
            s.blocked_by = running.key
        elif s.key in NEEDS_CLAUDE and not trusted:
            s.blocked = "Connect your Claude account first (step 1)."
            s.blocked_by = "claude"
        elif s.key == "profile" and not by_key["cv"].done:
            s.blocked = "Add your CV first (step 2)."
            s.blocked_by = "cv"


def build(system: System, tasks: TaskManager, kit_root: Path, demo: bool) -> Flow:
    claude = system.claude_path()
    trusted = system.folder_trusted(kit_root)
    cfg, cfg_problem = settings_state()
    questions = actions.read_questions()
    # Saving every answer empty is how the page's "Skip" works: nothing to add, so no Claude run.
    skipped = actions.answers_path().is_file() and not any(actions.read_answers().values())
    finish_task = tasks.get("profile-finish")
    check_task = tasks.get("check")
    scheduled = system.schedule_exists()

    steps = [
        Step(
            "claude",
            "Connect your Claude account",
            done=bool(claude) and trusted,
            info={"installed": bool(claude), "trusted": trusted, "signed_in": system.signed_in()},
        ),
        Step("cv", "Add your CV", done=bool(actions.cv_files()), info={"files": actions.cv_files()}),
        Step(
            "profile",
            "Build your profile",
            done=profile_ready(),
            task=tasks.get("profile-build"),
            info={"result": actions.read_profile_result()},
        ),
        Step(
            "questions",
            "A few questions about you",
            done=profile_ready()
            and (not questions or skipped or (finish_task is not None and finish_task.status == "ok")),
            task=finish_task,
            info={"questions": questions, "answers": actions.read_answers()},
        ),
        Step(
            "settings",
            "Choose what to look for",
            done=cfg is not None
            and bool(cfg["search"]["roles"])
            and actions.settings_confirmed_path().is_file(),
            info={"problem": cfg_problem},
        ),
        Step(
            "check",
            "Check everything",
            done=check_task is not None and check_task.status == "ok",
            task=check_task,
            info={"items": actions.read_check()},
        ),
        Step("test", "Try a test search", done=_test_search_done(tasks), task=tasks.get("test-search")),
        Step(
            "daily",
            "Start the daily search",
            done=scheduled and cfg is not None and cfg["run"]["mode"] == "draft",
            task=tasks.get("schedule") or tasks.get("unschedule"),
            info={
                "scheduled": scheduled,
                "mode": cfg["run"]["mode"] if cfg else None,
                "time": cfg["run"]["time"] if cfg else None,
            },
        ),
    ]
    building = steps[2].task is not None and steps[2].task.running
    for number, s in enumerate(steps, start=1):
        s.number = number
        # The profile build writes CLAUDE.md early and the questions last, so neither step is done until
        # it has finished; the same holds for any step while its own work is still running.
        if (s.task is not None and s.task.running) or (building and s.key == "questions"):
            s.done = False
    first_open = next((s for s in steps if not s.done), None)
    for s in steps:
        s.state = "done" if s.done else ("current" if s is first_open else "todo")
    busy = tasks.current()
    _block(steps, busy, trusted)
    return Flow(steps=steps, trusted=trusted, demo=demo, busy=busy)
