"""Long steps the dashboard starts in the background, one at a time.

Each kind keeps its last record in runs/app-tasks/<kind>.json and its output in <kind>.log, so the
setup page can show progress and results after a refresh or a restart of the dashboard.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Literal

from jobkit import root
from jobkit.io_util import atomic_write_json

from app.system import System

log = logging.getLogger("app.tasks")

Kind = Literal["profile-build", "profile-finish", "check", "test-search", "schedule", "unschedule"]
Status = Literal["running", "ok", "failed", "interrupted"]

LABELS: dict[str, str] = {
    "profile-build": "Reading your CV and building your profile",
    "profile-finish": "Adding your answers to your profile",
    "check": "Checking everything",
    "test-search": "Test search",
    "schedule": "Starting the daily search",
    "unschedule": "Pausing the daily search",
}
LOG_TAIL_CHARS = 6000


class BusyError(Exception):
    """Another task is still running."""


@dataclass(frozen=True)
class TaskRecord:
    kind: str
    status: Status
    started: str
    finished: str | None = None
    exit_code: int | None = None
    pid: int | None = None
    message: str = ""

    @property
    def label(self) -> str:
        return LABELS.get(self.kind, self.kind)

    @property
    def running(self) -> bool:
        return self.status == "running"


# Decides the final status and message once the process has exited: (record, log text) -> record.
Finisher = Callable[[TaskRecord, str], TaskRecord]


def tasks_dir() -> Path:
    return root() / "runs" / "app-tasks"


def _record_path(kind: str) -> Path:
    return tasks_dir() / f"{kind}.json"


def log_path(kind: str) -> Path:
    return tasks_dir() / f"{kind}.log"


def log_text(kind: str) -> str:
    path = log_path(kind)
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def log_tail(kind: str) -> str:
    """The end of a step's output as readable text (Claude's live JSON events turned back into prose)."""
    from app.activity import parse

    return parse(log_text(kind)).readable[-LOG_TAIL_CHARS:]


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _read(kind: str) -> TaskRecord | None:
    path = _record_path(kind)
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return TaskRecord(**{k: raw.get(k) for k in TaskRecord.__dataclass_fields__})
    except (OSError, ValueError, TypeError) as exc:
        log.warning("unreadable task record", extra={"kind": kind, "error": str(exc)})
        return None


def _write(record: TaskRecord) -> None:
    atomic_write_json(_record_path(record.kind), asdict(record))


def default_finish(record: TaskRecord, _log_text: str) -> TaskRecord:
    if record.exit_code == 0:
        return replace(record, status="ok", message=record.message or "Done.")
    return replace(record, status="failed", message=record.message or "It stopped with an error.")


class TaskManager:
    def __init__(self, system: System) -> None:
        self._system = system
        self._lock = threading.Lock()
        self._threads: dict[str, threading.Thread] = {}

    def get(self, kind: str) -> TaskRecord | None:
        record = _read(kind)
        if record is None or not record.running or kind in self._threads:
            return record
        # Started by an earlier copy of the dashboard: trust the process, not the file.
        if record.pid is not None and self._system.pid_alive(record.pid):
            return record
        stopped = replace(
            record,
            status="interrupted",
            finished=_now(),
            message="The dashboard was closed while this was running. Start it again.",
        )
        _write(stopped)
        return stopped

    def current(self) -> TaskRecord | None:
        for kind in LABELS:
            record = self.get(kind)
            if record and record.running:
                return record
        return None

    def start(
        self,
        kind: Kind,
        argv: list[str],
        cwd: Path,
        timeout_s: float,
        finish: Finisher = default_finish,
    ) -> TaskRecord:
        with self._lock:
            busy = self.current()
            if busy:
                raise BusyError(busy.label)
            tasks_dir().mkdir(parents=True, exist_ok=True)
            output = log_path(kind).open("wb")
            try:
                proc = self._system.start(argv, cwd, output)
            except OSError as exc:
                output.close()
                record = TaskRecord(kind, "failed", _now(), _now(), message=f"Could not start it: {exc}")
                _write(record)
                return record
            record = TaskRecord(kind, "running", _now(), pid=proc.pid)
            _write(record)
            log.info("task started", extra={"kind": kind, "pid": proc.pid})

            def watch() -> None:
                try:
                    try:
                        code = proc.wait(timeout=timeout_s)
                        done = replace(record, exit_code=code, finished=_now())
                    except Exception:  # noqa: BLE001 - a timeout or a dead handle both end the task
                        proc.kill()
                        done = replace(
                            record,
                            exit_code=-1,
                            finished=_now(),
                            message=f"It took longer than {int(timeout_s // 60)} minutes and was stopped.",
                        )
                    output.close()
                    text = log_path(kind).read_text(encoding="utf-8", errors="replace")
                    try:
                        final = finish(done, text)
                    except Exception as exc:  # a finisher bug must not leave the task "running"
                        log.exception("task finisher failed", extra={"kind": kind})
                        final = replace(done, status="failed", message=f"Could not read the result: {exc}")
                    _write(final)
                    log.info("task finished", extra={"kind": kind, "status": final.status})
                finally:
                    self._threads.pop(kind, None)

            thread = threading.Thread(target=watch, name=f"task-{kind}", daemon=True)
            self._threads[kind] = thread
            thread.start()
            return record

    def wait_all(self, timeout: float | None = 10) -> None:
        """Wait for running steps to finish (None: however long they take)."""
        for thread in list(self._threads.values()):
            thread.join(timeout)
