"""Applications history, status changes, job detail and file serving."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.tests.conftest import post


def status_of(root: Path, job_id: str) -> str:
    path = root / "documents" / "applications" / job_id / "pipeline.json"
    return str(json.loads(path.read_text(encoding="utf-8"))["status"])


def test_applications_lists_every_job_interviews_first(client: TestClient) -> None:
    text = client.get("/applications").text
    for company in ("Initech", "Globex", "Hooli", "Umbrella", "Vandelay Industries"):
        assert company in text
    assert text.index("Vandelay Industries") < text.index("Umbrella") < text.index("Initech")


def test_change_status_to_interview(client: TestClient, demo_root: Path) -> None:
    response = post(client, "/jobs/umbrella_data_engineer/status", {"status": "interview"})
    assert response.status_code == 303
    assert status_of(demo_root, "umbrella_data_engineer") == "interview"
    page = client.get(response.headers["location"]).text
    assert "Umbrella · Data Engineer marked Interview." in page


def test_change_status_rejects_unknown_values(client: TestClient, demo_root: Path) -> None:
    response = post(client, "/jobs/umbrella_data_engineer/status", {"status": "hired!!"})
    assert response.status_code == 400
    assert status_of(demo_root, "umbrella_data_engineer") == "applied"


def test_applications_empty_state(client: TestClient, demo_root: Path) -> None:
    for folder in (demo_root / "documents" / "applications").iterdir():
        (folder / "pipeline.json").unlink()
    assert "No applications yet." in client.get("/applications").text


def test_job_detail_shows_contacts_gaps_and_drafts(client: TestClient) -> None:
    text = client.get("/jobs/initech_data_analyst").text
    assert "Ana Example" in text
    assert "guessed, verify" in text
    assert "Requirements you don't meet yet" in text
    assert "dbt" in text
    assert "LinkedIn connection note" in text
    assert "I applied" in text


def test_job_detail_mark_returns_to_the_job(client: TestClient, demo_root: Path) -> None:
    response = post(client, "/jobs/hooli_analytics_engineer/mark", {"status": "applied", "back": "job"})
    assert response.headers["location"].startswith("/jobs/hooli_analytics_engineer?notice=marked")
    assert status_of(demo_root, "hooli_analytics_engineer") == "applied"
    text = client.get(response.headers["location"]).text
    assert ">I applied</button>" not in text  # the button, not the draft email's words


def test_job_detail_unknown(client: TestClient) -> None:
    response = client.get("/jobs/does_not_exist")
    assert response.status_code == 404
    assert "does not exist" in response.text


def test_serves_a_cv_pdf(client: TestClient) -> None:
    response = client.get("/files/cv/main_initech_data_analyst.pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")


def test_serves_answers_as_plain_text(client: TestClient) -> None:
    response = client.get("/files/documents/applications/initech_data_analyst/answers.txt")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    "path",
    [
        "/files/profile/config.yaml",
        "/files/job_search_tracker.csv",
        "/files/documents/applications/initech_data_analyst/pipeline.json",
        "/files/cv/../profile/config.yaml",
        "/files/cv/..%2F..%2Fprofile%2Fconfig.yaml",
        "/files/..%2F..%2F..%2FWindows%2Fwin.ini",
        "/files/C:/Windows/win.ini",
        "/files/cv/missing.pdf",
    ],
)
def test_refuses_anything_outside_the_output_folders(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 404
    assert "%PDF" not in response.text
    assert "version: 1" not in response.text


def test_refuses_a_pdf_that_is_outside_the_kit(client: TestClient, demo_root: Path) -> None:
    outside = demo_root.parent / "secret.pdf"
    outside.write_bytes(b"%PDF-1.4 secret")
    response = client.get("/files/cv/../../secret.pdf")
    assert response.status_code == 404


def test_refuses_a_pdf_inside_the_kit_but_outside_the_output_folders(
    client: TestClient, demo_root: Path
) -> None:
    original = demo_root / "documents" / "cv" / "my-original-cv.pdf"
    original.parent.mkdir(parents=True, exist_ok=True)
    original.write_bytes(b"%PDF-1.4 personal")
    assert client.get("/files/documents/cv/my-original-cv.pdf").status_code == 404


def test_refuses_encoded_traversal_to_a_pdf_outside_the_kit(client: TestClient, demo_root: Path) -> None:
    (demo_root.parent / "secret.pdf").write_bytes(b"%PDF-1.4 secret")
    response = client.get("/files/cv/%2E%2E/%2E%2E/secret.pdf")
    assert response.status_code == 404
    assert b"secret" not in response.content


def test_waiting_rows_do_not_preselect_a_sent_status(client: TestClient) -> None:
    text = client.get("/applications").text
    row = text[text.index('data-job="initech_data_analyst"') :]
    row = row[: row.index("</tr>")]
    assert 'value="applied" selected' not in row
    assert "Choose" in row


def _plant_record_outside_applications(demo_root: Path) -> Path:
    outside = demo_root / "outside" / "pipeline.json"
    outside.parent.mkdir()
    outside.write_text(
        json.dumps({"company": "Planted", "role": "Record", "status": "drafted"}), encoding="utf-8"
    )
    return outside


def test_job_ids_cannot_reach_records_outside_the_applications_folder(
    client: TestClient, demo_root: Path
) -> None:
    _plant_record_outside_applications(demo_root)
    response = client.get("/jobs/..%5C..%5Coutside")
    assert response.status_code == 404
    assert "Planted" not in response.text


def test_marking_cannot_rewrite_records_outside_the_applications_folder(
    client: TestClient, demo_root: Path
) -> None:
    outside = _plant_record_outside_applications(demo_root)
    before = outside.read_text(encoding="utf-8")
    response = post(client, "/jobs/..%5C..%5Coutside/mark", {"status": "applied"})
    assert response.status_code == 404
    assert outside.read_text(encoding="utf-8") == before


def test_later_status_changes_reach_the_framework_tracker(client: TestClient, demo_root: Path) -> None:
    post(client, "/jobs/umbrella_data_engineer/status", {"status": "interview"})
    csv_text = (demo_root / "job_search_tracker.csv").read_text(encoding="utf-8")
    assert "Umbrella,,Data Engineer,,,interview" in csv_text
    post(client, "/jobs/umbrella_data_engineer/status", {"status": "rejected"})
    csv_text = (demo_root / "job_search_tracker.csv").read_text(encoding="utf-8")
    assert "Umbrella,,Data Engineer,,,rejected" in csv_text


def test_a_closed_framework_row_is_never_reopened(client: TestClient, demo_root: Path) -> None:
    post(client, "/jobs/umbrella_data_engineer/status", {"status": "rejected"})
    post(client, "/jobs/umbrella_data_engineer/status", {"status": "interview"})
    csv_text = (demo_root / "job_search_tracker.csv").read_text(encoding="utf-8")
    assert "Umbrella,,Data Engineer,,,rejected" in csv_text
