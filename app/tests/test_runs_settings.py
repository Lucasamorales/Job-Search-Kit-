"""Runs, run logs, settings and the Update spreadsheet button."""

from __future__ import annotations

import shutil
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient
from jobkit import tracker

from app import data
from app.tests.conftest import post


def test_runs_list_newest_first_with_log_links(client: TestClient) -> None:
    text = client.get("/runs").text
    assert text.index("2026-11-25-0931") < text.index("2026-11-24-0930")
    assert 'href="/runs/2026-11-25-0931"' in text
    assert "a job site was down" in text


def test_runs_empty_state(client: TestClient, demo_root: Path) -> None:
    shutil.rmtree(demo_root / "runs")
    assert "No runs recorded yet." in client.get("/runs").text


def test_run_log_page(client: TestClient) -> None:
    response = client.get("/runs/2026-11-24-0930")
    assert response.status_code == 200
    assert "Daily run report" in response.text


@pytest.mark.parametrize("run_id", ["2026-01-01-0000", "..%2Fstate", "state", "2026-11-24-0930.json"])
def test_run_log_refuses_unknown_or_odd_ids(client: TestClient, run_id: str) -> None:
    assert client.get(f"/runs/{run_id}").status_code == 404


def test_settings_page_shows_the_settings_in_a_form(client: TestClient) -> None:
    text = client.get("/settings").text
    assert "Data Analyst\nBI Analyst</textarea>" in text
    assert 'name="filters.min_score" value="60"' in text
    assert "Job Tracker.xlsx" in text
    assert '<option value="honest_bridge" selected>' in text


def test_settings_page_explains_a_broken_settings_file(client: TestClient, demo_root: Path) -> None:
    (demo_root / "profile" / "config.yaml").write_text("version: 1\nrun:\n  time: noon\n", encoding="utf-8")
    response = client.get("/settings")
    assert response.status_code == 200
    assert "These settings can't be used yet" in response.text
    assert "run.time must look like 09:30" in response.text


def test_update_spreadsheet_creates_and_fills_it(client: TestClient, demo_root: Path) -> None:
    response = post(client, "/sync")
    assert response.headers["location"] == "/?notice=synced&changes=0"
    workbook = demo_root / "out" / "Job Tracker.xlsx"
    assert workbook.is_file()
    sheet = openpyxl.load_workbook(workbook)["To Apply"]
    companies = [sheet.cell(r, 3).value for r in range(2, sheet.max_row + 1)]
    assert companies == ["Initech", "Globex", "Hooli"]
    assert "Spreadsheet updated." in client.get(response.headers["location"]).text


def test_update_spreadsheet_picks_up_marks_made_in_the_sheet(client: TestClient, demo_root: Path) -> None:
    post(client, "/sync")
    workbook = demo_root / "out" / "Job Tracker.xlsx"
    wb = openpyxl.load_workbook(workbook)
    sheet = wb["To Apply"]
    head = {c.value: col for col, c in enumerate(sheet[1], start=1)}
    for r in range(2, sheet.max_row + 1):
        if sheet.cell(r, head["ID"]).value == "globex_bi_analyst":
            sheet.cell(r, head["Mark"]).value = "Applied"
    wb.save(workbook)
    response = post(client, "/sync")
    assert response.headers["location"] == "/?notice=synced&changes=1"
    assert "picked up 1 change(s)" in client.get(response.headers["location"]).text
    assert "Globex" not in client.get("/to-apply").text


def test_update_spreadsheet_while_it_is_open(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def locked(*_args: object, **_kwargs: object) -> dict[str, object]:
        raise tracker.TrackerLockedError("Job Tracker.xlsx")

    monkeypatch.setattr(tracker, "sync_excel", locked)
    response = post(client, "/sync")
    assert response.headers["location"] == "/?notice=tracker-open"
    assert "Close it and press Update spreadsheet again." in client.get(response.headers["location"]).text


def test_update_spreadsheet_with_broken_settings(client: TestClient, demo_root: Path) -> None:
    (demo_root / "profile" / "config.yaml").write_text("version: 2\n", encoding="utf-8")
    response = post(client, "/sync")
    assert response.headers["location"] == "/?notice=settings-problem"


def test_synced_notice_ignores_non_numbers(client: TestClient) -> None:
    text = client.get("/?notice=synced&changes=<b>9</b>").text
    assert "<b>9</b>" not in text
    assert "Spreadsheet updated." in text


def test_run_log_refuses_traversal_to_another_log_file(client: TestClient, demo_root: Path) -> None:
    (demo_root / "private.log").write_text("private notes", encoding="utf-8")
    response = client.get("/runs/..%2F..%2Fprivate")
    assert response.status_code == 404
    assert "private notes" not in response.text


def test_run_log_refuses_backslash_traversal(client: TestClient, demo_root: Path) -> None:
    (demo_root / "private.log").write_text("private notes", encoding="utf-8")
    response = client.get("/runs/..%5C..%5Cprivate")
    assert response.status_code == 404
    assert "private notes" not in response.text


@pytest.mark.parametrize("run_id", ["../../private", r"..\..\private", "2026-11-24-0930/../../../private"])
def test_run_log_reader_only_accepts_run_ids(
    demo_root: Path, monkeypatch: pytest.MonkeyPatch, run_id: str
) -> None:
    (demo_root / "private.log").write_text("private notes", encoding="utf-8")
    monkeypatch.setenv("JOBKIT_ROOT", str(demo_root))
    assert data.run_log(run_id) is None
    assert data.run_log("2026-11-24-0930") is not None


def test_a_dashboard_status_change_survives_the_next_spreadsheet_update(client: TestClient) -> None:
    post(client, "/sync")  # the sheet now shows Umbrella as Applied
    post(client, "/jobs/umbrella_data_engineer/status", {"status": "interview"})
    response = post(client, "/sync")
    assert response.headers["location"] == "/?notice=synced&changes=0"
    text = client.get("/applications").text
    row = text[text.index('data-job="umbrella_data_engineer"') :]
    assert "Interview" in row[: row.index("</tr>")]


def test_a_status_changed_in_the_sheet_is_still_picked_up(client: TestClient, demo_root: Path) -> None:
    post(client, "/sync")
    workbook = demo_root / "out" / "Job Tracker.xlsx"
    wb = openpyxl.load_workbook(workbook)
    sheet = wb["Applications"]
    head = {c.value: col for col, c in enumerate(sheet[1], start=1)}
    for r in range(2, sheet.max_row + 1):
        if sheet.cell(r, head["ID"]).value == "umbrella_data_engineer":
            sheet.cell(r, head["Status"]).value = "Rejected"
    wb.save(workbook)
    response = post(client, "/sync")
    assert response.headers["location"] == "/?notice=synced&changes=1"
    text = client.get("/applications").text
    row = text[text.index('data-job="umbrella_data_engineer"') :]
    assert "Rejected" in row[: row.index("</tr>")]
