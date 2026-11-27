"""Notifications: what finished (a step on Set up, a daily run) and whether a new version is out.

Each notice has a stable id; the page remembers which ids it has shown, so a notice appears once, on
whichever page is open when it arrives (or the next time the app is opened).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app import data, updates
from app.tasks import LABELS, TaskManager

Notice = dict[str, Any]

# kind -> (title when it worked, body when it worked, where it leads)
TASKS: dict[str, tuple[str, str, str]] = {
    "profile-build": (
        "Your profile is ready",
        "Claude read your CV. A few questions are next.",
        "/setup#step-questions",
    ),
    "profile-finish": ("Your answers are in", "They're part of your profile now.", "/setup#step-settings"),
    "check": ("Everything checks out", "The daily search has all it needs.", "/setup#step-test"),
    "test-search": ("Test search finished", "See what it found.", "/runs"),
    "schedule": (
        "The daily search is on",
        "It runs every day by itself. Nothing is ever sent for you.",
        "/setup#step-daily",
    ),
    "unschedule": (
        "The daily search is paused",
        "Start it again from Set up whenever you like.",
        "/setup#step-daily",
    ),
}


def _task_notices(tasks: TaskManager) -> list[Notice]:
    notices = []
    for kind in LABELS:
        record = tasks.get(kind)
        if record is None or record.running or not record.finished:
            continue
        title, body, link = TASKS.get(kind, (record.label, "", "/setup"))
        notice: Notice = {"id": f"task:{kind}:{record.finished}", "link": link, "tone": "ok"}
        if record.status == "ok":
            notice.update(title=title, body=body)
        else:
            notice.update(title=f"{record.label} stopped", body=record.message, tone="bad", link="/setup")
        notices.append(notice)
    return notices


def _run_notices() -> list[Notice]:
    """Daily runs (test searches are reported as a Set up step instead)."""
    notices = []
    for run in data.recent_runs(5):
        if run.mode == "dry_run" or run.status in ("running", "unknown"):
            continue
        drafted = run.summary.get("drafted")
        if run.status == "failed":
            notice: Notice = {
                "title": "The daily search stopped",
                "tone": "bad",
                "link": f"/runs/{run.id}",
                "body": "Open its log to see why. The next run tries again.",
            }
        elif isinstance(drafted, int) and drafted > 0:
            notice = {
                "title": "New jobs to apply to",
                "tone": "ok",
                "link": "/to-apply",
                "body": f"The daily search prepared {drafted} new {'jobs' if drafted != 1 else 'job'} "
                "with a CV and cover letter.",
            }
        else:
            notice = {
                "title": "Daily search finished",
                "tone": "ok",
                "link": "/runs",
                "body": "Nothing new worth a CV this time.",
            }
        notice["id"] = f"run:{run.id}:{run.status}"
        notices.append(notice)
    return notices


def _update_notice(root: Path) -> list[Notice]:
    found = updates.available(root)
    if found is None:
        return []
    latest, current = found
    return [
        {
            "id": f"update:{latest}",
            "title": "A new version is ready",
            "body": f"Job Search Kit {latest} is out (you have {current}). "
            "Install it over this one; your setup is kept.",
            "link": updates.DOWNLOAD,
            "external": True,
            "sticky": True,
            "tone": "ok",
        }
    ]


def collect(tasks: TaskManager, root: Path) -> list[Notice]:
    return _update_notice(root) + _run_notices() + _task_notices(tasks)
