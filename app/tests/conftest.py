from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import Page, sync_playwright

from app.demo import build_demo_workspace
from app.server import create_app
from app.serving import bind, make_server, serve_in_thread
from app.settings import AppSettings

ORIGIN = "http://127.0.0.1"


@pytest.fixture
def demo_root(tmp_path: Path) -> Path:
    return build_demo_workspace(tmp_path / "kit")


@pytest.fixture
def client(demo_root: Path) -> Iterator[TestClient]:
    app = create_app(AppSettings(root=demo_root))
    with TestClient(app, base_url=ORIGIN, raise_server_exceptions=False) as c:
        yield c


def post(client: TestClient, url: str, data: dict[str, str] | None = None) -> httpx.Response:
    """A form post as the dashboard's own pages send it (same origin)."""
    response: httpx.Response = client.post(
        url, data=data or {}, headers={"Origin": ORIGIN}, follow_redirects=False
    )
    return response


@pytest.fixture
def page() -> Iterator[Page]:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        yield context.new_page()
        browser.close()


@pytest.fixture
def live_url(demo_root: Path) -> Iterator[str]:
    sock = bind("127.0.0.1", 0)
    port = sock.getsockname()[1]
    server = make_server(create_app(AppSettings(root=demo_root, port=port)))
    thread = serve_in_thread(server, sock)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join()
