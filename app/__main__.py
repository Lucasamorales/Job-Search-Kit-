"""Start the dashboard: python -m app [--demo] [--no-browser]."""

from __future__ import annotations

import argparse
import importlib.util
import logging
import os
import sys
import tempfile
import webbrowser
from pathlib import Path

from app.logs import setup_logging

log = logging.getLogger("app")

REQUIRED = ("fastapi", "uvicorn", "jinja2", "multipart", "pydantic", "openpyxl", "yaml")


def missing_packages() -> list[str]:
    return [name for name in REQUIRED if importlib.util.find_spec(name) is None]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app", description=__doc__)
    parser.add_argument("--demo", action="store_true", help="serve made-up sample data instead of your own")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    args = parser.parse_args(argv)

    missing = missing_packages()
    if missing:
        sys.stderr.write(
            f"The dashboard needs some packages that are not installed yet ({', '.join(missing)}).\n"
            "Run Install.bat in the Job Search Kit folder, then try again.\n"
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
        sys.stderr.write(f"{exc}\n")
        return 2
    if args.demo:
        settings = settings.model_copy(update={"demo": True})
    setup_logging(settings.log_level)

    from app.server import create_app

    app = create_app(settings)
    try:
        sock = bind(settings.host, settings.port)
    except OSError as exc:
        log.error("cannot listen", extra={"port": settings.port, "error": str(exc)})
        sys.stderr.write(
            f"Port {settings.port} is busy (is the dashboard already open?). "
            "Close the other window, or set JOBKIT_UI_PORT to another number.\n"
        )
        return 1
    url = f"http://{settings.host}:{settings.port}/"
    log.info("dashboard starting", extra={"url": url, "root": str(settings.root), "demo": args.demo})
    if not args.no_browser:
        webbrowser.open(url)
    serve(make_server(app), sock)
    return 0


if __name__ == "__main__":
    sys.exit(main())
