"""Overview, To Apply and marking a job Applied / Skip."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import data
from app.tests.conftest import post


def job_record(root: Path, job_id: str) -> dict[str, object]:
    path = root / "documents" / "applications" / job_id / "pipeline.json"
    loaded: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://jobs.example.com/1", "https://jobs.example.com/1"),
        ("http://jobs.example.com/1", "http://jobs.example.com/1"),
        ("javascript:alert(1)", None),
        ("JavaScript:alert(1)", None),
        ("javascript://example.com/%0Aalert(1)", None),
        ("ftp://files.example.com/cv.pdf", None),
        ("data:text/html,<b>x</b>", None),
        ("file:///C:/Windows/win.ini", None),
        ("/relative/path", None),
        ("", None),
        (None, None),
        (42, None),
    ],
)
def test_only_web_links_survive(raw: object, expected: str | None) -> None:
    assert data.safe_url(raw) == expected


def test_overview_counts_the_demo_workspace(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    text = response.text
    assert "waiting for you to apply" in text
    assert "Initech · Data Analyst" in text
    assert "2026-11-25-0931" in text  # a recent run


def test_overview_empty_state(client: TestClient, demo_root: Path) -> None:
    shutil.rmtree(demo_root / "documents" / "applications")
    response = client.get("/")
    assert "No applications yet." in response.text


def test_overview_sends_a_new_user_to_setup(client: TestClient, demo_root: Path) -> None:
    (demo_root / "CLAUDE.md").write_text("# Job Application Assistant for [YOUR_NAME]\n", encoding="utf-8")
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/setup?first=overview"


def test_overview_lists_setup_problems(client: TestClient, demo_root: Path) -> None:
    (demo_root / "profile" / "config.yaml").write_text(
        "version: 1\nfilters:\n  min_score: 500\n", encoding="utf-8"
    )
    text = client.get("/").text
    assert "Things to fix" in text
    assert "profile/config.yaml has problems" in text


def test_to_apply_lists_waiting_jobs_best_first(client: TestClient) -> None:
    text = client.get("/to-apply").text
    order = [text.index(name) for name in ("Initech", "Globex", "Hooli")]
    assert order == sorted(order)
    assert "Umbrella" not in text  # already applied
    assert "guessed" in text
    assert "/files/cv/main_initech_data_analyst.pdf" in text


def test_to_apply_empty_state(client: TestClient) -> None:
    for job_id in ("initech_data_analyst", "globex_bi_analyst", "hooli_analytics_engineer"):
        post(client, f"/jobs/{job_id}/mark", {"status": "skipped"})
    assert "Nothing waiting." in client.get("/to-apply").text


def test_a_record_with_a_script_link_is_shown_without_the_link(client: TestClient, demo_root: Path) -> None:
    path = demo_root / "documents" / "applications" / "initech_data_analyst" / "pipeline.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["apply_url"] = "javascript:alert(document.cookie)"
    record["posting_url"] = "javascript://jobs.example.com/%0Aalert(1)"
    path.write_text(json.dumps(record), encoding="utf-8")
    text = client.get("/to-apply").text
    assert "Initech" in text
    assert "javascript:" not in text


def test_a_broken_record_is_reported_not_fatal(client: TestClient, demo_root: Path) -> None:
    bad = demo_root / "documents" / "applications" / "broken_job"
    bad.mkdir()
    (bad / "pipeline.json").write_text(json.dumps({"role": "No company"}), encoding="utf-8")
    response = client.get("/to-apply")
    assert response.status_code == 200
    assert "broken_job: the record could not be read" in response.text
    assert "Initech" in response.text


def test_mark_applied(client: TestClient, demo_root: Path) -> None:
    response = post(client, "/jobs/initech_data_analyst/mark", {"status": "applied"})
    assert response.status_code == 303
    assert response.headers["location"] == "/to-apply?notice=marked&job=initech_data_analyst&to=applied"
    record = job_record(demo_root, "initech_data_analyst")
    assert record["status"] == "applied"
    assert record["applied_on"]
    assert "Initech,,Data Analyst,,,applied" in (demo_root / "job_search_tracker.csv").read_text(
        encoding="utf-8"
    )
    page = client.get(response.headers["location"]).text
    assert "Initech · Data Analyst marked Applied." in page
    assert 'data-job="initech_data_analyst"' not in page


def test_mark_skip(client: TestClient, demo_root: Path) -> None:
    post(client, "/jobs/globex_bi_analyst/mark", {"status": "skipped"})
    assert job_record(demo_root, "globex_bi_analyst")["status"] == "skipped"


def test_mark_rejects_other_statuses(client: TestClient, demo_root: Path) -> None:
    response = post(client, "/jobs/initech_data_analyst/mark", {"status": "offer"})
    assert response.status_code == 400
    assert job_record(demo_root, "initech_data_analyst")["status"] == "drafted"


def test_mark_unknown_job(client: TestClient) -> None:
    response = post(client, "/jobs/nope/mark", {"status": "applied"})
    assert response.status_code == 404


def test_mark_while_another_step_holds_the_records(client: TestClient, demo_root: Path) -> None:
    (demo_root / "runs" / ".lock").write_text("sync pid 1", encoding="utf-8")
    response = post(client, "/jobs/initech_data_analyst/mark", {"status": "applied"})
    assert response.headers["location"] == "/to-apply?notice=busy"
    assert job_record(demo_root, "initech_data_analyst")["status"] == "drafted"
    assert "Try again in a minute" in client.get("/to-apply?notice=busy").text


def test_notice_text_is_built_by_the_server_never_echoed(client: TestClient) -> None:
    text = client.get("/to-apply?notice=marked&job=<script>x</script>&to=applied").text
    assert "<script>x</script>" not in text
    assert 'class="flash' not in text
