"""Start the dashboard on demo data, open pages in a real browser and save screenshots to artifacts/.

python scripts/drive.py                 every page in the feature map
python scripts/drive.py / /to-apply     just these routes
python scripts/drive.py --tag before    prefix the file names (before/after comparisons)
python scripts/drive.py --tour           first visit: each page opens with the wizard tour
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import ConsoleMessage, sync_playwright  # noqa: E402

from app.demo import build_demo_workspace  # noqa: E402
from app.server import create_app  # noqa: E402
from app.serving import bind, make_server, serve_in_thread  # noqa: E402
from app.settings import AppSettings  # noqa: E402

ARTIFACTS = ROOT / "artifacts"
DEFAULT_ROUTES = [
    "/setup",
    "/",
    "/to-apply",
    "/applications",
    "/jobs/initech_data_analyst",
    "/runs",
    "/runs/2026-11-24-0930",
    "/settings",
]


def slug(route: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", route.lower()).strip("-") or "home"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("routes", nargs="*", default=DEFAULT_ROUTES)
    parser.add_argument("--tag", default="")
    parser.add_argument("--tour", action="store_true", help="show each page's guided tour")
    args = parser.parse_args(argv)

    ARTIFACTS.mkdir(exist_ok=True)
    root = build_demo_workspace(Path(tempfile.mkdtemp(prefix="jobkit-drive-")))
    sock = bind("127.0.0.1", 0)
    port = sock.getsockname()[1]
    server = make_server(create_app(AppSettings(root=root, port=port, demo=True)))
    thread = serve_in_thread(server, sock)
    problems: list[str] = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            context = browser.new_context(viewport={"width": 1280, "height": 900})
            if not args.tour:
                pages = ["setup", "overview", "to-apply", "applications", "runs", "settings"]
                seen = json.dumps(dict.fromkeys(pages, 1))
                context.add_init_script(f"localStorage.setItem('jsk-tour-seen', '{seen}')")
            page = context.new_page()

            def on_console(msg: ConsoleMessage) -> None:
                if msg.type in ("error", "warning"):
                    problems.append(f"console {msg.type}: {msg.text}")

            page.on("console", on_console)
            for route in args.routes:
                response = page.goto(f"http://127.0.0.1:{port}{route}")
                status = response.status if response else 0
                name = f"{args.tag + '-' if args.tag else ''}{slug(route)}.png"
                page.screenshot(path=str(ARTIFACTS / name), full_page=True)
                print(f"{route} -> HTTP {status} -> artifacts/{name}")
                if status >= 400:
                    problems.append(f"{route} returned HTTP {status}")
            browser.close()
    finally:
        server.should_exit = True
        thread.join()
    for line in problems:
        print(f"PROBLEM {line}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
