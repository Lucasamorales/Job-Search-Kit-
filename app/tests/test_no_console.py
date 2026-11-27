"""Started from its icon the dashboard has no console, so nothing it runs may flash a console window."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

from app import actions, system

APP = Path(__file__).resolve().parents[1]


def test_every_program_the_app_starts_says_whether_it_gets_a_window() -> None:
    """A subprocess call without creationflags flashes a console window when the app runs from its icon."""
    missing = []
    for path in sorted(APP.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "subprocess"
                and node.func.attr in {"run", "Popen", "call", "check_call", "check_output"}
                and not any(k.arg == "creationflags" for k in node.keywords)
            ):
                missing.append(f"{path.name}:{node.lineno}")
    assert missing == [], "pass creationflags=NO_WINDOW (app.system) to: " + ", ".join(missing)


@pytest.mark.skipif(sys.platform != "win32", reason="window flags exist only on Windows")
def test_the_daily_task_check_runs_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []

    def fake_run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        calls.append(kwargs)
        return subprocess.CompletedProcess(["schtasks"], 1)

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert system.RealSystem().schedule_exists() is False
    assert system.NO_WINDOW != 0  # CREATE_NO_WINDOW on Windows
    assert calls[0]["creationflags"] == system.NO_WINDOW


def test_the_check_uses_the_console_python_next_to_pythonw(tmp_path: Path) -> None:
    pythonw = tmp_path / "pythonw.exe"
    python = tmp_path / "python.exe"
    pythonw.write_bytes(b"")
    assert actions.console_python(str(pythonw)) == str(pythonw)  # no console Python beside it: keep it
    python.write_bytes(b"")
    assert actions.console_python(str(pythonw)) == str(python)
    assert actions.console_python(str(python)) == str(python)
