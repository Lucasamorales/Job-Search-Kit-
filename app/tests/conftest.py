from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO

import httpx
import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import Page, sync_playwright

from app.demo import build_demo_workspace
from app.server import create_app
from app.serving import bind, make_server, serve_in_thread
from app.settings import AppSettings

ORIGIN = "http://127.0.0.1"


@pytest.fixture(autouse=True)
def no_real_app_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test opens a real Edge window on the computer running the tests."""
    monkeypatch.setattr("app.window.find_app_browser", lambda: None)


@pytest.fixture
def demo_root(tmp_path: Path) -> Path:
    return build_demo_workspace(tmp_path / "kit")


@dataclass
class FakeProcess:
    pid: int
    code: int

    def poll(self) -> int | None:
        return self.code

    def wait(self, timeout: float | None = None) -> int:
        return self.code

    def kill(self) -> None:
        pass


# What a fake program does when started: write output, maybe change files, and return an exit code.
Behaviour = Callable[[list[str]], tuple[int, str]]


@dataclass
class FakeSystem:
    """Stands in for the computer: no real program starts and no real scheduled task is touched."""

    claude: str | None = "claude"
    trusted: bool = True
    signed: bool = True
    scheduled: bool = False
    alive: bool = False
    release: str | None = None  # the newest version GitHub would report
    release_asks: int = 0
    behaviour: Behaviour = field(default=lambda argv: (0, ""))
    started: list[list[str]] = field(default_factory=list)
    windows: list[list[str]] = field(default_factory=list)

    def claude_path(self) -> str | None:
        return self.claude

    def folder_trusted(self, root: Path) -> bool:
        return self.trusted

    def signed_in(self) -> bool:
        return self.signed

    def schedule_exists(self) -> bool:
        return self.scheduled

    def pid_alive(self, pid: int) -> bool:
        return self.alive

    def start(self, argv: list[str], cwd: Path, output: IO[bytes]) -> FakeProcess:
        self.started.append(argv)
        code, text = self.behaviour(argv)
        output.write(text.encode("utf-8"))
        output.flush()
        return FakeProcess(pid=4242, code=code)

    def open_window(self, argv: list[str], cwd: Path) -> None:
        self.windows.append(argv)

    def latest_release(self) -> str | None:
        self.release_asks += 1
        return self.release


@pytest.fixture
def system() -> FakeSystem:
    return FakeSystem()


@pytest.fixture
def client(demo_root: Path, system: FakeSystem) -> Iterator[TestClient]:
    app = create_app(AppSettings(root=demo_root), system=system)
    with TestClient(app, base_url=ORIGIN, raise_server_exceptions=False) as c:
        yield c


def wait_tasks(client: TestClient) -> None:
    client.app.state.tasks.wait_all()  # type: ignore[attr-defined]


def post(client: TestClient, url: str, data: dict[str, str] | None = None) -> httpx.Response:
    """A form post as the dashboard's own pages send it (same origin)."""
    response: httpx.Response = client.post(
        url, data=data or {}, headers={"Origin": ORIGIN}, follow_redirects=False
    )
    return response


TOUR_PAGES = ("setup", "overview", "to-apply", "applications", "runs", "settings")


def _browser_page(tour_seen: bool) -> Iterator[Page]:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        if tour_seen:
            # The tour opens by itself on a first visit and dims the page; flows that click through
            # the dashboard start as a returning user.
            seen = "{" + ",".join(f'"{p}":1' for p in TOUR_PAGES) + "}"
            context.add_init_script(f"localStorage.setItem('jsk-tour-seen', '{seen}')")
        yield context.new_page()
        browser.close()


@pytest.fixture
def page() -> Iterator[Page]:
    yield from _browser_page(tour_seen=True)


@pytest.fixture
def first_visit_page() -> Iterator[Page]:
    yield from _browser_page(tour_seen=False)


@pytest.fixture
def live_url(demo_root: Path) -> Iterator[str]:
    sock = bind("127.0.0.1", 0)
    port = sock.getsockname()[1]
    server = make_server(create_app(AppSettings(root=demo_root, port=port), system=FakeSystem()))
    thread = serve_in_thread(server, sock)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join()
