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

    page.get_by_role("link", name="To Apply", exact=True).click()
    expect(page.get_by_role("heading", name="To Apply")).to_be_visible()
    row = page.locator('tr[data-job="initech_data_analyst"]')
    expect(row).to_be_visible()

    row.get_by_role("button", name="Applied").click()
    expect(page.get_by_role("status")).to_have_text("Initech · Data Analyst marked Applied.")
    expect(page.locator('tr[data-job="initech_data_analyst"]')).to_have_count(0)

    page.get_by_role("link", name="Applications", exact=True).click()
    applied_row = page.locator('tr[data-job="initech_data_analyst"]')
    expect(applied_row.locator(".badge")).to_have_text("Applied")

    applied_row.get_by_role("link", name="Initech").click()
    expect(page.get_by_role("heading", name="Initech · Data Analyst")).to_be_visible()
    expect(page.get_by_text("Ana Example")).to_be_visible()

    page.get_by_role("link", name="Overview", exact=True).click()
    page.get_by_role("button", name="Update spreadsheet").click()
    expect(page.get_by_role("status")).to_have_text("Spreadsheet updated.")
    assert errors == []


@pytest.mark.smoke
@pytest.mark.parametrize(
    "path", ["/", "/to-apply", "/applications", "/jobs/hooli_analytics_engineer", "/runs"]
)
def test_pages_fit_a_phone_screen(page: Page, live_url: str, path: str) -> None:
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{live_url}{path}")
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
