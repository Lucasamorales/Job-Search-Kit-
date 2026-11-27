"""Start the dashboard: python -m app [--demo] [--no-browser].

It opens in its own app window (app/window.py) and stops when that window is closed. Started from the
Job Search Kit launcher (pythonw, no console), output goes to runs/dashboard.log and problems are shown
in a message box, since there is no console to print them in.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import os
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import TextIO

from app import window
from app.logs import setup_logging

log = logging.getLogger("app")

REQUIRED = ("fastapi", "uvicorn", "jinja2", "multipart", "pydantic", "openpyxl", "yaml")
KIT_ROOT = Path(__file__).resolve().parent.parent
LOG_LIMIT_BYTES = 1_000_000
FINISH_INSTALLING = (
    "Open 'Finish installing Job Search Kit' from the Start menu (or run Install.bat), then try again."
)


def missing_packages() -> list[str]:
    return [name for name in REQUIRED if importlib.util.find_spec(name) is None]


def show_message(text: str) -> None:
    """A Windows message box: with no console, the user would otherwise never see the problem."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, "Job Search Kit", 0x30)  # type: ignore[attr-defined,unused-ignore]


def log_file(root: Path) -> Path:
    # Not runs/logs: that folder holds the daily runs' logs, which the run script prunes and doctor reads.
    return root / "runs" / "dashboard.log"


def open_log_stream(root: Path) -> TextIO:
    path = log_file(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.stat().st_size > LOG_LIMIT_BYTES:
        path.replace(path.with_suffix(".log.1"))
    return path.open("a", encoding="utf-8", buffering=1)


def already_running(host: str, port: int, root: Path) -> bool:
    """True when this kit's own dashboard (same folder) already answers on the port."""
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/api/instance", timeout=2) as response:
            info = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(info, dict) and info.get("app") == "job-search-kit" and info.get("root") == str(root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app", description=__doc__)
    parser.add_argument("--demo", action="store_true", help="serve made-up sample data instead of your own")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    args = parser.parse_args(argv)

    windowed = sys.stderr is None
    if windowed:
        stream = open_log_stream(Path(os.environ.get("JOBKIT_ROOT") or KIT_ROOT))
        sys.stdout = sys.stderr = stream

    def tell(text: str) -> None:
        sys.stderr.write(text if text.endswith("\n") else text + "\n")
        if windowed:
            show_message(text)

    missing = missing_packages()
    if missing:
        tell(
            f"The dashboard needs some packages that are not installed yet ({', '.join(missing)}).\n"
            f"{FINISH_INSTALLING}"
        )
        return 1

    from app.serving import bind, make_server, serve
    from app.settings import SettingsError, load_settings

    if args.demo:
        from app.demo import build_demo_workspace

        demo_root = Path(tempfile.mkdtemp(prefix="jobkit-demo-"))
        build_demo_workspace(demo_root)
        os.environ["JOBKIT_ROOT"] = str(demo_root)

    try:
        settings = load_settings()
    except SettingsError as exc:
        tell(str(exc))
        return 2
    if args.demo:
        settings = settings.model_copy(update={"demo": True})
    setup_logging(settings.log_level)

    from app.server import create_app

    url = f"http://{settings.host}:{settings.port}/"
    app = create_app(settings)
    try:
        sock = bind(settings.host, settings.port)
    except OSError as exc:
        if already_running(settings.host, settings.port, settings.root):
            # Opening the kit again while it runs just brings its window back.
            log.info("dashboard already running", extra={"url": url})
            if not args.no_browser:
                window.open_window(url, settings.root)
            return 0
        log.error("cannot listen", extra={"port": settings.port, "error": str(exc)})
        tell(
            f"Port {settings.port} is busy (is the dashboard already open?). "
            "Close the other window, or set JOBKIT_UI_PORT to another number."
        )
        return 1
    log.info("dashboard starting", extra={"url": url, "root": str(settings.root), "demo": args.demo})
    server = make_server(app)
    app.state.server = server  # the "Close the app" button stops it
    if not args.no_browser:
        opened = window.open_window(url, settings.root)
        if opened is not None:
            window.stop_with_window(opened, server, app.state.tasks)
    serve(server, sock)
    return 0


if __name__ == "__main__":
    sys.exit(main())
