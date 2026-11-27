"""Searching, filtering, ordering and paging the job lists, and the pages that use it."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st

from app import listing
from app.data import Job
from app.tests.conftest import post

SORTS = ("score", "newest", "company")


def job(n: int, **fields: object) -> Job:
    base: dict[str, object] = {
        "id": f"job_{n}",
        "company": f"Company {n:02d}",
        "role": "Data Analyst",
        "score": 50 + n % 50,
        "drafted": f"2026-11-{1 + n % 28:02d}",
        "apply_via": "Lever" if n % 2 else "Greenhouse",
    }
    return Job.model_validate({**base, **fields})


def test_bad_values_in_the_address_fall_back_to_defaults() -> None:
    query = listing.parse(
        {
            "q": "  data   analyst " + "x" * 200,
            "min_score": "65",
            "sort": "drop table",
            "page": "-3",
            "status": "nope",
        },
        SORTS,
        ("applied",),
    )
    assert query.q.startswith("data analyst x")
    assert len(query.q) == listing.MAX_TEXT
    assert (query.min_score, query.sort, query.page, query.status) == (0, "score", 1, "")


def test_search_matches_every_word_in_company_or_role() -> None:
    jobs = [job(1, company="Initech", role="Data Analyst"), job(2, company="Globex", role="BI Analyst")]
    found = listing.select(jobs, listing.Query(q="analyst initech"))
    assert [j.company for j in found.items] == ["Initech"]
    assert listing.select(jobs, listing.Query(q="ANALYST")).total == 2


def test_filters_by_site_status_and_score() -> None:
    jobs = [job(1, score=85), job(2, score=65), job(3, score=75, status="applied")]
    assert [j.id for j in listing.select(jobs, listing.Query(min_score=70)).items] == ["job_1", "job_3"]
    assert [j.id for j in listing.select(jobs, listing.Query(via="Greenhouse")).items] == ["job_2"]
    assert [j.id for j in listing.select(jobs, listing.Query(status="applied")).items] == ["job_3"]


def test_orders() -> None:
    jobs = [
        job(1, company="B", score=60, drafted="2026-11-03"),
        job(2, company="A", score=90, drafted="2026-11-01"),
    ]
    assert [j.company for j in listing.select(jobs, listing.Query(sort="score")).items] == ["A", "B"]
    assert [j.company for j in listing.select(jobs, listing.Query(sort="newest")).items] == ["B", "A"]
    assert [j.company for j in listing.select(jobs, listing.Query(sort="company")).items] == ["A", "B"]


def test_a_page_past_the_end_shows_the_last_page() -> None:
    result = listing.select([job(n) for n in range(23)], listing.Query(page=9))
    assert (result.query.page, result.pages, result.first, result.last, len(result.items)) == (
        3,
        3,
        21,
        23,
        3,
    )


@given(
    count=st.integers(min_value=0, max_value=45),
    sort=st.sampled_from(["score", "newest", "company", "status"]),
    min_score=st.sampled_from(listing.SCORE_CHOICES),
)
def test_pages_show_every_matching_job_exactly_once(count: int, sort: str, min_score: int) -> None:
    jobs = [job(n) for n in range(count)]
    first = listing.select(jobs, listing.Query(sort=sort, min_score=min_score))
    seen = [
        j.id
        for page in range(1, first.pages + 1)
        for j in listing.select(jobs, listing.Query(sort=sort, min_score=min_score, page=page)).items
    ]
    assert len(seen) == len(set(seen)) == first.total
    assert set(seen) == {j.id for j in jobs if (j.score or 0) >= min_score}
    assert all(
        len(listing.select(jobs, listing.Query(page=p)).items) <= listing.PAGE_SIZE for p in range(1, 6)
    )


# --- the pages ---


def add_waiting_jobs(root: Path, count: int) -> None:
    for n in range(count):
        folder = root / "documents" / "applications" / f"extra_{n:02d}"
        folder.mkdir(parents=True)
        record = {
            "company": f"Extra {n:02d}",
            "role": "Analyst",
            "status": "drafted",
            "score": 60 + n % 30,
            "drafted": "2026-11-21",
            "apply_via": "Lever",
        }
        (folder / "pipeline.json").write_text(json.dumps(record), encoding="utf-8")


def test_to_apply_comes_in_pages_of_ten(client: TestClient, demo_root: Path) -> None:
    add_waiting_jobs(demo_root, 22)  # plus the demo's 3 waiting jobs
    first = client.get("/to-apply").text
    assert first.count('class="jobcard"') == 10
    assert "Showing 1\N{EN DASH}10 of 25" in first
    assert 'href="/to-apply?page=2"' in first
    last = client.get("/to-apply?page=3").text
    assert last.count('class="jobcard"') == 5
    assert "Page 3 of 3" in last


def test_to_apply_search_and_no_matches(client: TestClient) -> None:
    found = client.get("/to-apply?q=globex").text
    assert 'data-job="globex_bi_analyst"' in found
    assert 'data-job="initech_data_analyst"' not in found
    assert "Showing 1\N{EN DASH}1 of 1 matching (3 in all)" in found
    nothing = client.get("/to-apply?q=nobody").text
    assert "No jobs match these filters." in nothing


def test_marking_a_job_keeps_the_filters_and_page(client: TestClient, demo_root: Path) -> None:
    add_waiting_jobs(demo_root, 22)
    response = post(
        client, "/jobs/extra_05/mark", {"status": "skipped", "list": "q=extra&sort=company&page=2"}
    )
    assert response.headers["location"].startswith("/to-apply?q=extra&sort=company&page=2&notice=marked")


def test_the_list_state_from_a_form_is_rebuilt_not_echoed(client: TestClient) -> None:
    sneaky = "q=x&page=2&notice=synced&next=https://evil.example"
    response = post(client, "/jobs/hooli_analytics_engineer/mark", {"status": "skipped", "list": sneaky})
    location = response.headers["location"]
    assert location.startswith("/to-apply?q=x&page=2&notice=marked")
    assert "evil" not in location
    assert location.count("notice=") == 1


def test_applications_filter_by_status(client: TestClient) -> None:
    text = client.get("/applications?status=interview").text
    assert 'data-job="vandelay_reporting_analyst"' in text
    assert 'data-job="initech_data_analyst"' not in text
    response = post(
        client, "/jobs/initech_data_analyst/status", {"status": "applied", "list": "status=drafted"}
    )
    assert response.headers["location"].startswith("/applications?status=drafted&notice=marked")


@pytest.mark.parametrize("path", ["/", "/to-apply", "/applications", "/runs"])
def test_pages_send_a_new_user_to_setup_and_say_why(client: TestClient, demo_root: Path, path: str) -> None:
    (demo_root / "CLAUDE.md").write_text("# Job Application Assistant for [YOUR_NAME]\n", encoding="utf-8")
    response = client.get(path, follow_redirects=False)
    assert response.status_code == 303
    key = "overview" if path == "/" else path.strip("/")
    assert response.headers["location"] == f"/setup?first={key}"
    assert (
        "Set up comes first" in client.get(response.headers["location"]).text
    )  # shown without JavaScript too
