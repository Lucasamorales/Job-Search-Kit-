"""End-to-end smoke test: a real browser against a real server on the demo workspace."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from playwright.sync_api import ConsoleMessage, FilePayload, Page, expect, sync_playwright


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
    row = page.locator('[data-job="initech_data_analyst"]')
    expect(row).to_be_visible()

    row.get_by_role("button", name="Applied").click()
    expect(page.get_by_role("status")).to_have_text("Initech · Data Analyst marked Applied.")
    expect(page.locator('[data-job="initech_data_analyst"]')).to_have_count(0)

    page.get_by_role("link", name="Applications", exact=True).click()
    applied_row = page.locator('tr[data-job="initech_data_analyst"]')
    expect(applied_row.locator(".badge")).to_have_text("Applied")

    applied_row.get_by_role("link", name="Initech").click()
    expect(page.get_by_role("heading", name="Initech · Data Analyst")).to_be_visible()
    expect(page.locator("table").get_by_text("Ana Example")).to_be_visible()  # the contacts table

    page.get_by_role("link", name="Overview", exact=True).click()
    page.get_by_role("button", name="Update spreadsheet").click()
    expect(page.get_by_role("status")).to_have_text("Spreadsheet updated.")
    assert errors == []


@pytest.mark.smoke
@pytest.mark.parametrize(
    "path",
    ["/", "/setup", "/to-apply", "/applications", "/jobs/hooli_analytics_engineer", "/runs", "/settings"],
)
def test_pages_fit_a_phone_screen(page: Page, live_url: str, path: str) -> None:
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{live_url}{path}")
    assert page.evaluate("document.documentElement.scrollWidth") <= 390


@pytest.mark.smoke
def test_the_wizard_tour_opens_on_a_first_visit(first_visit_page: Page, live_url: str) -> None:
    page = first_visit_page
    page.goto(f"{live_url}/")
    dialog = page.get_by_role("dialog", name="Tutorial")
    expect(dialog).to_be_visible()
    expect(dialog.locator(".tour-title")).to_have_text("Your scoreboard")
    expect(page.locator('[data-tour="overview-counts"]')).to_have_class("cards tour-lit")
    expect(dialog.get_by_role("button", name="Back")).to_be_hidden()

    dialog.get_by_role("button", name="Continue").click()
    expect(dialog.locator(".tour-count")).to_have_text("2 / 3")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)

    page.reload()  # seen once: a returning visit stays quiet until the ? tab is pressed
    expect(page.get_by_role("dialog", name="Tutorial")).to_have_count(0)
    page.get_by_role("button", name="Tutorial for this page").click()
    expect(page.get_by_role("dialog", name="Tutorial")).to_be_visible()


@pytest.mark.smoke
def test_cv_picker_shows_the_file_and_unlocks_upload(page: Page, live_url: str) -> None:
    page.goto(f"{live_url}/setup")
    upload = page.locator('[data-tour="setup-cv-upload"]')
    expect(upload).to_be_disabled()
    cv: FilePayload = {"name": "maria-cv.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4\n"}
    page.locator("#cv-file").set_input_files(files=cv)
    expect(page.locator(".filepick-name")).to_have_text("maria-cv.pdf")
    expect(page.locator(".filepick")).to_have_class("filepick has-file")
    expect(upload).to_be_enabled()


@pytest.mark.smoke
def test_pages_load_nothing_from_the_internet(first_visit_page: Page, live_url: str) -> None:
    """The footer promises everything stays on this computer, so fonts, images and scripts are local."""
    page = first_visit_page
    requested: list[str] = []
    page.on("request", lambda request: requested.append(request.url))
    for path in ("/setup", "/", "/to-apply", "/settings"):
        page.goto(f"{live_url}{path}")
        page.wait_for_load_state("networkidle")
    assert requested
    assert [url for url in requested if not url.startswith(live_url)] == []
    page.evaluate("document.fonts.ready")
    assert page.evaluate("document.fonts.check('24px \"Jersey 10\"')")
    assert page.evaluate("document.fonts.check('600 17px \"Pixelify Sans\"')")
    loaded = page.evaluate("[...document.fonts].filter(f => f.status === 'loaded').map(f => f.family)")
    assert {"Jersey 10", "Pixelify Sans"} <= {name.strip('"') for name in loaded}


@pytest.mark.smoke
def test_the_wizard_says_to_set_up_first(page: Page, live_url: str, demo_root: Path) -> None:
    (demo_root / "CLAUDE.md").write_text("# Job Application Assistant for [YOUR_NAME]\n", encoding="utf-8")
    page.goto(f"{live_url}/setup")
    page.get_by_role("link", name="Overview", exact=True).click()
    dialog = page.get_by_role("dialog", name="Tutorial")
    expect(dialog.locator(".tour-title")).to_have_text("Set up comes first")
    expect(dialog.locator(".tour-body")).to_contain_text("The Overview fills up with your jobs")
    current = page.locator(".step.current")
    expect(current).to_have_class(re.compile(r"\btour-lit\b"))


@pytest.mark.smoke
def test_filters_pick_a_job_and_page_through(page: Page, live_url: str) -> None:
    page.goto(f"{live_url}/to-apply")
    page.get_by_label("Order").select_option("company")  # changing a menu applies it right away
    expect(page).to_have_url(re.compile(r"sort=company"))
    page.get_by_label("Search").fill("hooli")
    page.get_by_role("button", name="Search").click()
    expect(page.locator(".jobcard")).to_have_count(1)
    page.locator('[data-job="hooli_analytics_engineer"]').get_by_role("button", name="Skip").click()
    expect(page).to_have_url(re.compile(r"q=hooli"))  # back on the same filtered list
    expect(page.get_by_text("No jobs match these filters.")).to_be_visible()


@pytest.mark.smoke
def test_a_finished_step_slides_in_a_notification(page: Page, live_url: str, demo_root: Path) -> None:
    page.goto(f"{live_url}/to-apply")
    page.wait_for_load_state("networkidle")  # the first visit only learns what already happened
    tasks = demo_root / "runs" / "app-tasks"
    tasks.mkdir(parents=True, exist_ok=True)
    (tasks / "check.json").write_text(
        '{"kind": "check", "status": "ok", "started": "2026-11-27T18:00:00", '
        '"finished": "2026-11-27T18:00:30", "pid": 1, "message": "", "exit_code": 0}',
        encoding="utf-8",
    )
    toast = page.locator(".toast")
    expect(toast).to_have_count(1, timeout=12000)
    expect(toast.locator(".toast-title")).to_have_text("Everything checks out")
    expect(toast).to_have_attribute("href", "/setup#step-test")
    page.reload()  # a notice is shown once, not again on the next page
    page.wait_for_function("Number(document.body.dataset.noticeChecks || 0) >= 1")
    expect(page.locator(".toast")).to_have_count(0)


@pytest.mark.smoke
def test_a_running_step_ticks_and_shows_what_claude_is_doing(demo_root: Path) -> None:
    from app.server import create_app
    from app.serving import bind, make_server, serve_in_thread
    from app.settings import AppSettings
    from app.tests.conftest import FakeSystem

    tasks = demo_root / "runs" / "app-tasks"
    tasks.mkdir(parents=True, exist_ok=True)
    (tasks / "profile-build.json").write_text(
        '{"kind": "profile-build", "status": "running", "started": "2026-11-27T17:27:38", "pid": 1}',
        encoding="utf-8",
    )
    step = '{"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read", '
    (tasks / "profile-build.log").write_text(
        step + '"input": {"file_path": "cv.pdf"}}]}}\n', encoding="utf-8"
    )
    sock = bind("127.0.0.1", 0)
    port = sock.getsockname()[1]
    server = make_server(create_app(AppSettings(root=demo_root, port=port), system=FakeSystem(alive=True)))
    thread = serve_in_thread(server, sock)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            tab = browser.new_page()
            tab.goto(f"http://127.0.0.1:{port}/setup")
            panel = tab.locator('[data-working="profile-build"]')
            expect(panel.locator("[data-activity]")).to_contain_text("Reading your CV")
            expect(panel.locator("[data-elapsed]")).to_contain_text("so far")
            expect(panel.locator("[data-lore]")).not_to_be_empty()
            (tasks / "profile-build.log").write_text(
                step
                + '"input": {"file_path": "cv.pdf"}}]}}\n'
                + step.replace("Read", "Write")
                + '"input": {"file_path": "profile/config.yaml"}}]}}\n',
                encoding="utf-8",
            )
            expect(panel.locator("[data-activity]")).to_contain_text("Writing your settings", timeout=8000)
            browser.close()
    finally:
        server.should_exit = True
        thread.join()


@pytest.mark.smoke
def test_copy_puts_the_answer_on_the_clipboard(page: Page, live_url: str) -> None:
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=live_url)
    page.goto(f"{live_url}/to-apply")
    page.locator('[data-job="initech_data_analyst"]').get_by_role("link", name="Form answers").click()
    expect(page.get_by_role("heading", name="Form answers")).to_be_visible()
    card = page.locator(".answercard", has_text="Why do you want to work at Initech?")
    card.get_by_role("button", name="Copy").click()
    expect(card.get_by_role("button", name="Copied")).to_be_visible()
    copied = page.evaluate("navigator.clipboard.readText()")
    assert copied.startswith("Your team turns messy operations data")
    assert "NOTE TO SELF" not in copied
