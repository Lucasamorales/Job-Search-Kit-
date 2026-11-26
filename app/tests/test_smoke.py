"""End-to-end smoke test: a real browser against a real server on the demo workspace."""

from __future__ import annotations

import pytest
from playwright.sync_api import ConsoleMessage, Page, expect


@pytest.mark.smoke
def test_main_flow(page: Page, live_url: str) -> None:
    errors: list[str] = []

    def on_console(msg: ConsoleMessage) -> None:
        if msg.type == "error":
            errors.append(msg.text)

    page.on("console", on_console)
    page.goto(f"{live_url}/")
    expect(page.get_by_role("heading", name="Overview")).to_be_visible()
    assert errors == []
