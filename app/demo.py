"""A made-up workspace (fictional people and companies) for the demo, the smoke test and the driver."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from app.settings import DEFAULT_ROOT

CSV_HEADER = (
    "date,company,sector,role,role_type,channel,status,contact_person,fit_rating,notes,"
    "cv_file,cover_letter_file,source,deadline"
)

JOBS: dict[str, dict[str, object]] = {
    "initech_data_analyst": {
        "company": "Initech",
        "role": "Data Analyst",
        "score": 84,
        "pay": "EUR 45-55k/year",
        "apply_via": "Greenhouse",
        "needs_account": False,
        "blockers": [],
        "todo": "",
        "contacts": [
            {
                "name": "Ana Example",
                "title": "Talent Partner",
                "linkedin": "https://www.linkedin.com/in/ana-example",
                "email": "ana@initech.example",
                "email_guessed": True,
                "source": "company team page",
            }
        ],
        "gaps": ["dbt"],
        "status": "drafted",
    },
    "globex_bi_analyst": {
        "company": "Globex",
        "role": "BI Analyst",
        "score": 77,
        "pay": None,
        "apply_via": "Workday",
        "needs_account": True,
        "blockers": ["Needs an account on Globex's Workday site"],
        "todo": "Create an account on Globex's Workday site, then apply with the CV and letter here.",
        "contacts": [],
        "gaps": [],
        "status": "drafted",
    },
    "hooli_analytics_engineer": {
        "company": "Hooli",
        "role": "Analytics Engineer",
        "score": 68,
        "pay": "EUR 60k/year",
        "apply_via": "Lever",
        "needs_account": False,
        "blockers": ["The posting asks for a short video introduction"],
        "todo": "Record a 1-minute video (script in the form answers), then apply.",
        "contacts": [
            {
                "name": "Sam Placeholder",
                "title": "Head of Data",
                "linkedin": None,
                "email": None,
                "email_guessed": False,
                "source": "posting",
            }
        ],
        "gaps": [],
        "status": "drafted",
    },
    "umbrella_data_engineer": {
        "company": "Umbrella",
        "role": "Data Engineer",
        "score": 71,
        "pay": None,
        "apply_via": "Ashby",
        "needs_account": False,
        "blockers": [],
        "todo": "",
        "contacts": [],
        "gaps": [],
        "status": "applied",
        "applied_on": "2026-11-18",
    },
    "vandelay_reporting_analyst": {
        "company": "Vandelay Industries",
        "role": "Reporting Analyst",
        "score": 80,
        "pay": "EUR 50k/year",
        "apply_via": "Teamtailor",
        "needs_account": False,
        "blockers": [],
        "todo": "",
        "contacts": [],
        "gaps": [],
        "status": "interview",
        "applied_on": "2026-11-12",
    },
}


def _pdf(text: str) -> bytes:
    """A minimal one-page PDF with one line of text, valid enough for any viewer."""
    stream = f"BT /F1 18 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


# Shaped like the files the daily run writes (08-application-forms.md, daily-run.md); a made-up person.
# Claude writes each answer paragraph on one line, so Copy pastes it without stray line breaks.
DEMO_WHY = (
    "Your team turns messy operations data into decisions people act on the same week, "
    "which is the part of my reporting work I enjoy most."
)
DEMO_ANSWERS = """APPLICATION ANSWERS - {company}, {role}
Apply on: https://jobs.example.com/apply
Found via: LinkedIn

Nothing has been submitted. Copy what you need into the form.

==================================================================
APPLICATION FORM
==================================================================
First Name*: Alex
Last Name*: Demo
Email*: alex.demo@example.com
LinkedIn Profile: https://www.linkedin.com/in/alex-demo

------------------------------------------------------------------
Why do you want to work at {company}?
{why}
[NOTE TO SELF: mention the weekly dashboard if they ask for an example.]

------------------------------------------------------------------
What are your salary expectations?
EUR 50,000 a year, open to discussing the full package.

==================================================================
STANDARD SHORT ANSWERS
==================================================================
How did you hear about us?
LinkedIn
"""

DEMO_OUTREACH = """# Outreach - {company}

Nothing here has been sent.

## Contacts

1. **Ana Example**, Talent Partner (company team page)

## LinkedIn connection note

Hi Ana, I just applied for the {role} role at {company} and would love to connect.

## Cold email

**Subject:** {role} application

Hi Ana,

I applied for the {role} role today. My reporting work cut a weekly report from two days to three hours.

Best,
Alex
"""


def build_demo_workspace(root: Path) -> Path:
    """Create the demo workspace under `root` and return it."""
    (root / "config").mkdir(parents=True, exist_ok=True)
    shutil.copy(DEFAULT_ROOT / "config" / "config.example.yaml", root / "config" / "config.example.yaml")
    (root / ".claude").mkdir(exist_ok=True)
    shutil.copy(DEFAULT_ROOT / ".claude" / "settings.json", root / ".claude" / "settings.json")
    (root / "profile").mkdir(exist_ok=True)
    tracker = (root / "out" / "Job Tracker.xlsx").as_posix()
    (root / "profile" / "config.yaml").write_text(
        "version: 1\n"
        "candidate:\n  full_name: Alex Demo\n  location: Lisbon, Portugal\n"
        "search:\n  roles: [Data Analyst, BI Analyst]\n"
        f"tracker:\n  path: '{tracker}'\n"
        "run:\n  mode: draft\n",
        encoding="utf-8",
    )
    (root / "CLAUDE.md").write_text("# Job Application Assistant for Alex Demo\n", encoding="utf-8")
    # The job-site switches on the Settings page read each site's SKILL.md; copies keep the demo's
    # switches from touching the real kit's files.
    for site in (DEFAULT_ROOT / ".agents" / "skills").glob("*/SKILL.md"):
        target = root / ".agents" / "skills" / site.parent.name / "SKILL.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(site, target)
    for out_dir in ("cv", "cover_letters"):
        (root / out_dir).mkdir(exist_ok=True)

    csv_rows = [CSV_HEADER]
    for job_id, job in JOBS.items():
        folder = root / "documents" / "applications" / job_id
        folder.mkdir(parents=True, exist_ok=True)
        cv = f"cv/main_{job_id}.pdf"
        cover = f"cover_letters/cover_{job_id}.pdf"
        (root / cv).write_bytes(_pdf(f"CV for {job['company']} - {job['role']}"))
        (root / cover).write_bytes(_pdf(f"Cover letter for {job['company']}"))
        answers = folder / "answers.txt"
        answers.write_text(
            DEMO_ANSWERS.format(company=job["company"], role=job["role"], why=DEMO_WHY), encoding="utf-8"
        )
        outreach = folder / "outreach.md"
        outreach.write_text(DEMO_OUTREACH.format(company=job["company"], role=job["role"]), encoding="utf-8")
        record = {
            "posting_url": f"https://jobs.example.com/{job_id}",
            "apply_url": f"https://jobs.example.com/{job_id}/apply",
            "cv_pdf": cv,
            "cover_pdf": cover,
            "answers_file": answers.relative_to(root).as_posix(),
            "outreach_file": outreach.relative_to(root).as_posix(),
            "drafted": "2026-11-20",
            "applied_on": None,
            "rules_hash": "demo",
            **job,
        }
        (folder / "pipeline.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        csv_rows.append(
            f"2026-11-20,{job['company']},,{job['role']},,,{job['status']},,{job['score']},,{cv},{cover},demo,"
        )
    (root / "job_search_tracker.csv").write_text("\r\n".join(csv_rows) + "\r\n", encoding="utf-8")

    runs = root / "runs"
    (runs / "logs").mkdir(parents=True, exist_ok=True)
    for run_id, status, summary in (
        ("2026-11-24-0930", "ok", {"found": 212, "scored": 40, "drafted": 3, "skipped": 6, "waiting": 3}),
        (
            "2026-11-25-0931",
            "partial",
            {"found": 198, "scored": 40, "drafted": 0, "text": "a job site was down"},
        ),
    ):
        (runs / f"{run_id}.json").write_text(
            json.dumps(
                {"id": run_id, "mode": "draft", "status": status, "missed_days": 0, "summary": summary}
            ),
            encoding="utf-8",
        )
        (runs / "logs" / f"{run_id}.log").write_text(
            f"09:30:00 Starting: claude /daily-run (mode draft)\n# Daily run report\nStatus: {status}\n",
            encoding="utf-8",
        )
    return root
