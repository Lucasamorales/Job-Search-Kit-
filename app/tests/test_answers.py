"""Form answers and message drafts as cards with Copy buttons."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.answers import parse_answers, parse_outreach
from app.demo import DEMO_ANSWERS, DEMO_OUTREACH, DEMO_WHY

ANSWERS = DEMO_ANSWERS.format(company="Initech", role="Data Analyst", why=DEMO_WHY)


def test_sections_questions_fields_and_notes() -> None:
    doc = parse_answers(ANSWERS)
    assert doc.intro[0] == "APPLICATION ANSWERS - Initech, Data Analyst"
    assert [s.title for s in doc.sections] == ["APPLICATION FORM", "STANDARD SHORT ANSWERS"]
    form = doc.sections[0].cards
    assert form[0].fields[:2] == [("First Name", "Alex"), ("Last Name", "Demo")]
    why = form[1]
    assert why.question == "Why do you want to work at Initech?"
    assert why.answer.startswith("Your team turns messy operations data")
    assert "NOTE TO SELF" not in why.answer  # never ends up in what Copy copies
    assert why.notes == ["mention the weekly dashboard if they ask for an example."]
    assert doc.sections[1].cards[0].answer == "LinkedIn"


def test_an_unusual_file_still_shows_as_text() -> None:
    doc = parse_answers("Just one paragraph the form can take as it is.\nSecond line.")
    assert doc.sections[0].cards[0].answer == "Just one paragraph the form can take as it is.\nSecond line."
    assert parse_answers("").empty


def test_a_note_split_over_lines_is_kept_out_of_the_answer() -> None:
    card = parse_answers("Why us?\nBecause.\n[NOTE TO SELF: first line\nsecond line]\n").sections[0].cards[0]
    assert card.answer == "Because."
    assert card.notes == ["first line second line"]


def test_message_drafts() -> None:
    intro, drafts = parse_outreach(DEMO_OUTREACH.format(company="Initech", role="Data Analyst"))
    assert intro == ["Nothing here has been sent."]
    assert [(d.title, d.copyable) for d in drafts] == [
        ("Contacts", False),
        ("LinkedIn connection note", True),
        ("Cold email", True),
    ]


def test_the_page_shows_cards_with_copy_buttons(client: TestClient) -> None:
    text = client.get("/jobs/initech_data_analyst/answers").text
    assert "Why do you want to work at Initech?" in text
    assert 'data-copy="Alex"' in text  # each form field has its own Copy
    assert 'class="selfnote"' in text
    assert "Application form</h2>" in text  # capitals shown like the other headings
    assert 'data-copy="Subject: Data Analyst application' in text  # no ** in what is copied
    assert "<strong>Subject:</strong>" in text  # but shown in bold


def test_to_apply_and_the_job_page_link_to_it(client: TestClient) -> None:
    assert (
        'href="/jobs/initech_data_analyst/answers" data-tour="job-form-answers"'
        in client.get("/to-apply").text
    )
    job = client.get("/jobs/initech_data_analyst").text
    assert 'href="/jobs/initech_data_analyst/answers"' in job
    assert "LinkedIn connection note" in job  # the drafts are cards there too


def test_text_from_a_posting_cannot_inject_markup(client: TestClient, demo_root: Path) -> None:
    folder = demo_root / "documents" / "applications" / "initech_data_analyst"
    (folder / "answers.txt").write_text(
        "Why us?\n<script>alert(1)</script> see javascript:alert(2) and https://ok.example/x?a=1&b=2\n",
        encoding="utf-8",
    )
    text = client.get("/jobs/initech_data_analyst/answers").text
    assert "<script>alert(1)</script>" not in text
    assert "&lt;script&gt;" in text
    assert 'href="javascript' not in text
    assert 'href="https://ok.example/x?a=1&amp;b=2"' in text


def test_missing_answers_and_unknown_jobs(client: TestClient, demo_root: Path) -> None:
    (demo_root / "documents" / "applications" / "hooli_analytics_engineer" / "answers.txt").unlink()
    assert "No form answers for this job." in client.get("/jobs/hooli_analytics_engineer/answers").text
    assert client.get("/jobs/nobody/answers").status_code == 404
