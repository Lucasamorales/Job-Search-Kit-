"""What the dashboard asks of this computer: Claude Code's state, the daily schedule, starting programs.

Everything that touches the machine outside the kit's own files goes through `System`, so tests swap in
a fake and never start a real program or register a real scheduled task.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import IO, Protocol

from jobkit import envpaths

log = logging.getLogger("app.system")
TASK_NAME = "Job Search Kit - daily run"
# Started from its icon the dashboard has no console, so Windows gives every console program it runs a
# window of its own that flashes open and shut. This keeps them hidden (it means nothing off Windows).
# The flags exist only on Windows; an if-statement (not a conditional expression) lets the type checker
# skip the Windows branch when it checks the code as Linux, as CI does.
if sys.platform == "win32":
    NO_WINDOW = subprocess.CREATE_NO_WINDOW
    NEW_CONSOLE = subprocess.CREATE_NEW_CONSOLE
else:
    NO_WINDOW = 0
    NEW_CONSOLE = 0


class Process(Protocol):
    pid: int

    def poll(self) -> int | None: ...

    def wait(self, timeout: float | None = None) -> int: ...

    def kill(self) -> None: ...


class System(Protocol):
    def claude_path(self) -> str | None: ...

    def folder_trusted(self, root: Path) -> bool: ...

    def signed_in(self) -> bool: ...

    def schedule_exists(self) -> bool: ...

    def pid_alive(self, pid: int) -> bool: ...

    def start(self, argv: list[str], cwd: Path, output: IO[bytes]) -> Process: ...

    def open_window(self, argv: list[str], cwd: Path) -> None: ...

    def latest_release(self) -> str | None: ...


def _claude_state() -> dict[str, object]:
    try:
        data = json.loads((Path.home() / ".claude.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


class RealSystem:
    def claude_path(self) -> str | None:
        return envpaths.find("claude")

    def folder_trusted(self, root: Path) -> bool:
        # Same test as tools/doctor.py: Claude Code records the answer to "trust this folder" per path.
        projects = _claude_state().get("projects")
        if not isinstance(projects, dict):
            return False
        keys = {str(root), root.as_posix(), str(root).replace("\\", "/")}
        return any(
            isinstance(projects.get(k), dict) and projects[k].get("hasTrustDialogAccepted") for k in keys
        )

    def signed_in(self) -> bool:
        # Only a hint: someone who pays with an API key has no claude.ai account recorded here.
        return bool(_claude_state().get("oauthAccount"))

    def schedule_exists(self) -> bool:
        if os.name != "nt":
            return False
        try:
            result = subprocess.run(  # noqa: S603 - fixed command, no user input
                ["schtasks", "/Query", "/TN", TASK_NAME],  # noqa: S607 - a Windows system tool
                capture_output=True,
                timeout=20,
                check=False,
                creationflags=NO_WINDOW,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return result.returncode == 0

    def pid_alive(self, pid: int) -> bool:
        if os.name != "nt":
            try:
                os.kill(pid, 0)
            except OSError:
                return False
            return True
        # os.kill on Windows terminates the process, so ask the kernel instead.
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined,unused-ignore]
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)

    def start(self, argv: list[str], cwd: Path, output: IO[bytes]) -> Process:
        return subprocess.Popen(  # noqa: S603 - argv is built by app.actions from fixed parts
            argv,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=NO_WINDOW,
        )

    def open_window(self, argv: list[str], cwd: Path) -> None:
        subprocess.Popen(argv, cwd=cwd, creationflags=NEW_CONSOLE)  # noqa: S603 - fixed launcher in the kit

    def latest_release(self) -> str | None:
        """The newest published version of the kit on GitHub, or None when it can't be reached."""
        import urllib.request

        from app.updates import REPO

        request = urllib.request.Request(
            f"https://api.github.com/repos/{REPO}/releases/latest",
            headers={"Accept": "application/vnd.github+json", "User-Agent": "job-search-kit-update-check"},
        )
        try:
            with urllib.request.urlopen(request, timeout=8) as response:  # noqa: S310 - fixed https URL
                tag = json.loads(response.read().decode("utf-8")).get("tag_name")
        except (OSError, ValueError) as exc:
            log.info("update check unavailable", extra={"error": str(exc)})
            return None
        return str(tag) if tag else None
