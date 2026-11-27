"""The kit's own app window: Edge (or Chrome) in app mode, with a browser profile of its own.

App mode gives a plain window with the page's title and icon and no tabs or address bar. Its own
profile (in runs/app-window) keeps it apart from the user's browsing and makes the window its own
process, so the dashboard can stop when that process ends.
"""

from __future__ import annotations

import logging
import os
import subprocess
import threading
import webbrowser
from pathlib import Path
from typing import Protocol

from app.system import NO_WINDOW

log = logging.getLogger("app.window")

WINDOW_SIZE = "1280,880"


def _candidates() -> list[Path]:
    places = [os.environ.get(v, "") for v in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
    browsers = [
        Path("Microsoft", "Edge", "Application", "msedge.exe"),
        Path("Google", "Chrome", "Application", "chrome.exe"),
    ]
    return [Path(place) / browser for browser in browsers for place in places if place]


def find_app_browser() -> str | None:
    """Edge first (it ships with Windows 10 and 11), then Chrome; None if neither is installed."""
    return next((str(path) for path in _candidates() if path.is_file()), None)


def profile_dir(root: Path) -> Path:
    return root / "runs" / "app-window"


def window_command(browser: str, url: str, root: Path) -> list[str]:
    return [
        browser,
        f"--app={url}",
        f"--user-data-dir={profile_dir(root)}",
        "--no-first-run",
        "--no-default-browser-check",
        f"--window-size={WINDOW_SIZE}",
    ]


class Waitable(Protocol):
    def wait(self, timeout: float | None = None) -> int: ...


def open_window(url: str, root: Path) -> Waitable | None:
    """Open the app window; without Edge or Chrome, fall back to the default browser (returns None)."""
    browser = find_app_browser()
    if browser is None:
        log.info("no app-mode browser found, using the default browser")
        webbrowser.open(url)
        return None
    try:
        return subprocess.Popen(  # noqa: S603 - fixed browser path and flags
            window_command(browser, url, root), creationflags=NO_WINDOW
        )
    except OSError as exc:
        log.warning("app window did not open, using the default browser", extra={"error": str(exc)})
        webbrowser.open(url)
        return None


class Stoppable(Protocol):
    should_exit: bool


class Finishing(Protocol):
    def wait_all(self, timeout: float | None = 10) -> None: ...


def stop_with_window(window: Waitable, server: Stoppable, tasks: Finishing) -> threading.Thread:
    """When the window closes, let running steps (a profile build, a test search) finish, then stop."""

    def watch() -> None:
        window.wait()
        log.info("app window closed")
        tasks.wait_all(None)
        server.should_exit = True

    thread = threading.Thread(target=watch, name="app-window", daemon=True)
    thread.start()
    return thread
