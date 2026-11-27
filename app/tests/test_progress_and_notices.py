"""Live progress of a running step, notifications, and the daily update check."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app import activity, updates
from app.tests.conftest import FakeSystem

CLAUDE_STREAM = "\n".join(
    json.dumps(e)
    for e in [
        {"type": "system", "subtype": "init"},
        {
            "type": "assistant",
            "message": {
                "content": [
                    {
                        "type": "tool_use",
                        "name": "Read",
                        "input": {"file_path": "C:\\kit\\documents\\cv\\cv.pdf"},
                    }
                ]
            },
        },
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "Your CV is clear."}]}},
        {
            "type": "assistant",
            "message": {
                "content": [
                    {
                        "type": "tool_use",
                        "name": "Write",
                        "input": {"file_path": "C:/kit/profile/config.yaml"},
                    }
                ]
            },
        },
        {"type": "result", "subtype": "success", "result": "Profile built.", "is_error": False},
    ]
)


def test_claude_stream_becomes_plain_progress() -> None:
    now = activity.parse(CLAUDE_STREAM)
    assert now.actions == 2
    assert now.latest == "Writing your settings"
    assert now.readable == "Your CV is clear.\n\nProfile built."  # what "Show what happened" displays


def test_plain_output_passes_through() -> None:
    now = activity.parse("Starting: claude /daily-run\nFinished.\n")
    assert (now.actions, now.latest) == (0, None)
    assert now.readable.startswith("Starting: claude /daily-run")


def test_tool_lines() -> None:
    assert activity.describe("Read", {"file_path": "x/cv.pdf"}) == "Reading your CV"
    assert activity.describe("Edit", {"file_path": "unknown.md"}) == "Writing unknown.md"
    assert (
        activity.describe("Bash", {"command": "python tools/pipeline.py config check"})
        == "Checking your settings"
    )
    assert activity.describe("WebSearch", {}) == "Looking something up online"


def _task(root: Path, kind: str, status: str, finished: str | None = None, message: str = "") -> None:
    folder = root / "runs" / "app-tasks"
    folder.mkdir(parents=True, exist_ok=True)
    record = {
        "kind": kind,
        "status": status,
        "started": "2026-11-27T17:27:38",
        "finished": finished,
        "pid": 99,
        "message": message,
        "exit_code": 0 if status == "ok" else None,
    }
    (folder / f"{kind}.json").write_text(json.dumps(record), encoding="utf-8")


def test_a_running_build_shows_the_sigil_and_live_progress(
    client: TestClient, system: FakeSystem, demo_root: Path
) -> None:
    system.alive = True
    _task(demo_root, "profile-build", "running")
    (demo_root / "runs" / "app-tasks" / "profile-build.log").write_text(CLAUDE_STREAM, encoding="utf-8")
    now = client.get("/api/activity").json()
    assert now["busy"] == "profile-build"
    assert now["latest"] == "Writing your settings"
    assert now["typical"] == "usually 5 to 10 minutes"
    page = client.get("/setup").text
    assert 'data-working="profile-build"' in page
    assert 'class="sigil"' in page
    assert "Writing your settings" in page
    assert "usually 5 to 10 minutes" in page


def test_idle_activity_is_empty(client: TestClient) -> None:
    assert client.get("/api/activity").json() == {"busy": None}


def test_a_failed_step_shows_readable_output_not_raw_json(
    client: TestClient, system: FakeSystem, demo_root: Path
) -> None:
    _task(demo_root, "profile-build", "failed", "2026-11-27T17:40:00", "That didn't finish.")
    (demo_root / "runs" / "app-tasks" / "profile-build.log").write_text(CLAUDE_STREAM, encoding="utf-8")
    page = client.get("/setup").text
    assert "Profile built." in page
    assert "tool_use" not in page


def test_notices_for_finished_steps_and_runs(client: TestClient, demo_root: Path) -> None:
    _task(demo_root, "check", "ok", "2026-11-27T18:00:00")
    _task(demo_root, "test-search", "failed", "2026-11-27T18:05:00", "The test search stopped with an error.")
    notices = {n["id"]: n for n in client.get("/api/notices").json()}
    assert notices["task:check:2026-11-27T18:00:00"]["title"] == "Everything checks out"
    failed = notices["task:test-search:2026-11-27T18:05:00"]
    assert (failed["tone"], failed["body"]) == ("bad", "The test search stopped with an error.")
    # The demo's daily runs: one drafted 3 jobs, one drafted none.
    assert notices["run:2026-11-24-0930:ok"]["title"] == "New jobs to apply to"
    assert "3 new jobs" in notices["run:2026-11-24-0930:ok"]["body"]
    assert notices["run:2026-11-25-0931:partial"]["title"] == "Daily search finished"


def test_a_running_step_is_not_news_yet(client: TestClient, system: FakeSystem, demo_root: Path) -> None:
    system.alive = True
    _task(demo_root, "check", "running")
    assert not [n for n in client.get("/api/notices").json() if n["id"].startswith("task:")]


# --- the update check ---


def test_version_order() -> None:
    assert updates.is_newer("v0.4.0", "0.3.0")
    assert updates.is_newer("1.0.0", "0.10.9")
    assert not updates.is_newer("v0.3.0", "0.3.0")
    assert not updates.is_newer("nightly", "0.3.0")


def test_a_development_copy_never_asks(tmp_path: Path) -> None:
    system = FakeSystem(release="v9.9.9")
    updates.refresh(tmp_path, system)
    assert system.release_asks == 0
    assert updates.available(tmp_path) is None


def test_an_installed_copy_asks_once_a_day_and_says_so(client: TestClient, demo_root: Path) -> None:
    (demo_root / "VERSION").write_text("0.3.0\n", encoding="utf-8")
    system = FakeSystem(release="v0.4.0")
    monday = dt.datetime(2026, 11, 30, 9, 0)
    updates.refresh(demo_root, system, now=monday)
    updates.refresh(demo_root, system, now=monday + dt.timedelta(hours=5))
    assert system.release_asks == 1
    assert updates.available(demo_root) == ("0.4.0", "0.3.0")
    notice = client.get("/api/notices").json()[0]
    assert notice["id"] == "update:0.4.0"
    assert notice["link"] == updates.DOWNLOAD
    assert notice["sticky"] is True
    updates.refresh(demo_root, system, now=monday + dt.timedelta(days=1))
    assert system.release_asks == 2


def test_offline_keeps_the_last_answer(tmp_path: Path) -> None:
    (tmp_path / "VERSION").write_text("0.3.0", encoding="utf-8")
    monday = dt.datetime(2026, 11, 30, 9, 0)
    updates.refresh(tmp_path, FakeSystem(release="v0.4.0"), now=monday)
    updates.refresh(tmp_path, FakeSystem(release=None), now=monday + dt.timedelta(days=2))
    assert updates.available(tmp_path) == ("0.4.0", "0.3.0")
