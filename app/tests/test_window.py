"""The app window: which browser runs it, how it is started, and that closing it stops the dashboard."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from app import window

real_find_app_browser = window.find_app_browser  # conftest replaces it for every other test


def _install(base: Path, *parts: str) -> Path:
    path = base.joinpath(*parts)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"")
    return path


def test_edge_is_preferred_then_chrome(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for var in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        monkeypatch.setenv(var, str(tmp_path / var))
    assert real_find_app_browser() is None
    chrome = _install(tmp_path / "PROGRAMFILES", "Google", "Chrome", "Application", "chrome.exe")
    assert real_find_app_browser() == str(chrome)
    edge = _install(tmp_path / "LOCALAPPDATA", "Microsoft", "Edge", "Application", "msedge.exe")
    assert real_find_app_browser() == str(edge)


def test_the_window_is_an_app_with_its_own_profile(tmp_path: Path) -> None:
    command = window.window_command("msedge.exe", "http://127.0.0.1:8765/", tmp_path)
    assert command[0] == "msedge.exe"
    assert "--app=http://127.0.0.1:8765/" in command
    assert f"--user-data-dir={tmp_path / 'runs' / 'app-window'}" in command
    assert "--no-first-run" in command


def test_without_edge_or_chrome_the_default_browser_opens(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    assert window.open_window("http://127.0.0.1:8765/", Path()) is None
    assert opened == ["http://127.0.0.1:8765/"]


class _Window:
    def __init__(self) -> None:
        self.closed = threading.Event()

    def wait(self, timeout: float | None = None) -> int:
        self.closed.wait()
        return 0


class _Server:
    should_exit = False


class _Tasks:
    def __init__(self, server: _Server) -> None:
        self.server = server
        self.waited_with: list[float | None] = []
        self.server_stopped_before = False

    def wait_all(self, timeout: float | None = 10) -> None:
        self.waited_with.append(timeout)
        self.server_stopped_before = self.server.should_exit


def test_closing_the_window_stops_the_dashboard_after_running_steps() -> None:
    app_window, server = _Window(), _Server()
    tasks = _Tasks(server)
    watcher = window.stop_with_window(app_window, server, tasks)
    assert server.should_exit is False  # still open
    app_window.closed.set()
    watcher.join(5)
    assert server.should_exit is True
    assert tasks.waited_with == [None]  # a profile build or test search may take long: wait for it
    assert tasks.server_stopped_before is False
