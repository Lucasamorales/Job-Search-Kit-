"""The setup page: each step's state, the buttons' guards, and the background tasks they start."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from app.tests.conftest import ORIGIN, FakeSystem, post, wait_tasks

PDF = b"%PDF-1.4\n% made-up CV\n"


def upload(client: TestClient, data: bytes, name: str = "my cv.pdf") -> object:
    return client.post(
        "/setup/cv",
        files={"cv": (name, data, "application/pdf")},
        headers={"Origin": ORIGIN},
        follow_redirects=False,
    )


def state(client: TestClient) -> dict[str, object]:
    result: dict[str, object] = client.get("/api/state").json()
    return result


def step_states(client: TestClient) -> dict[str, str]:
    steps = state(client)["steps"]
    assert isinstance(steps, list)
    return {s["key"]: s["state"] for s in steps}


def test_the_first_unfinished_step_is_next(client: TestClient) -> None:
    states = step_states(client)
    assert list(states) == ["claude", "cv", "profile", "questions", "settings", "check", "test", "daily"]
    assert states["claude"] == "done"
    assert states["cv"] == "current"
    assert "Add your CV" in client.get("/setup").text


def test_untrusted_folder_blocks_every_step_that_runs_claude(client: TestClient, system: FakeSystem) -> None:
    system.trusted = False
    upload(client, PDF)
    for url in ("/setup/profile", "/setup/test-search", "/setup/start"):
        response = post(client, url)
        assert response.headers["location"].startswith("/setup?notice=untrusted"), url
    assert system.started == []
    assert step_states(client)["claude"] == "current"


def test_open_claude_starts_the_launcher_window(client: TestClient, system: FakeSystem) -> None:
    system.trusted = False
    response = post(client, "/setup/claude")
    assert "notice=claude-opened" in response.headers["location"]
    assert system.windows
    assert system.windows[0][-1].endswith("Start-Claude.bat")


def test_missing_claude_says_to_run_the_installer(client: TestClient, system: FakeSystem) -> None:
    system.claude = None
    response = post(client, "/setup/check")
    assert "notice=no-claude" in response.headers["location"]
    assert "Install.bat" in client.get(response.headers["location"]).text


def test_demo_refuses_buttons_that_start_programs(demo_root: Path, system: FakeSystem) -> None:
    from app.server import create_app
    from app.settings import AppSettings

    app = create_app(AppSettings(root=demo_root, demo=True), system=system)
    with TestClient(app, base_url=ORIGIN) as client:
        for url in ("/setup/claude", "/setup/profile", "/setup/check", "/setup/start", "/setup/pause"):
            assert "notice=demo" in post(client, url).headers["location"], url
        assert "notice=demo" in upload(client, PDF).headers["location"]  # type: ignore[attr-defined]
    assert system.started == []
    assert system.windows == []


def test_cv_upload_keeps_one_pdf_under_a_fixed_name(client: TestClient, demo_root: Path) -> None:
    folder = demo_root / "documents" / "cv"
    folder.mkdir(parents=True)
    (folder / "old.pdf").write_bytes(PDF)
    response = upload(client, PDF, name="..\\..\\evil.pdf")
    assert response.headers["location"].startswith("/setup?notice=cv-saved")  # type: ignore[attr-defined]
    assert sorted(p.name for p in folder.iterdir()) == ["cv.pdf"]
    assert step_states(client)["cv"] == "done"


def test_cv_upload_refuses_what_is_not_a_pdf(client: TestClient, demo_root: Path) -> None:
    response = upload(client, b"MZ this is a program")
    assert response.status_code == 200  # type: ignore[attr-defined]
    assert "doesn&#39;t look like a PDF" in response.text  # type: ignore[attr-defined]
    assert not (demo_root / "documents" / "cv").exists()


def test_cv_upload_refuses_a_huge_file(client: TestClient) -> None:
    response = upload(client, PDF + b"0" * (10 * 1024 * 1024))
    assert "bigger than 10 MB" in response.text  # type: ignore[attr-defined]


def _profile_writer(demo_root: Path, step: str, questions: list[dict[str, str]] | None = None):  # type: ignore[no-untyped-def]
    def behaviour(argv: list[str]) -> tuple[int, str]:
        if questions is not None:
            (demo_root / "profile" / "app-questions.json").write_text(
                json.dumps({"questions": questions}), encoding="utf-8"
            )
        (demo_root / "profile" / "app-profile-result.json").write_text(
            json.dumps({"step": step, "status": "ok", "message": "Done.", "summary": ["Name: Alex Demo"]}),
            encoding="utf-8",
        )
        return 0, "ok\n"

    return behaviour


def test_profile_build_runs_claude_headless_and_reads_its_result(
    client: TestClient, system: FakeSystem, demo_root: Path
) -> None:
    upload(client, PDF)
    system.behaviour = _profile_writer(
        demo_root,
        "build",
        [{"topic": "Goals", "question": "What do you want next?", "hint": "", "suggested": ""}],
    )
    response = post(client, "/setup/profile")
    assert "notice=started" in response.headers["location"]
    wait_tasks(client)
    argv = system.started[0]
    assert argv[1:4] == ["-p", "/app-profile build", "--permission-mode"]
    assert argv[4] == "auto"  # from the settings file, never from the page
    task = json.loads((demo_root / "runs" / "app-tasks" / "profile-build.json").read_text(encoding="utf-8"))
    assert task["status"] == "ok"
    page = client.get("/setup").text
    assert "Name: Alex Demo" in page
    assert "What do you want next?" in page
    assert step_states(client)["questions"] == "current"


def test_profile_build_without_a_result_is_a_failure(
    client: TestClient, system: FakeSystem, demo_root: Path
) -> None:
    upload(client, PDF)
    system.behaviour = lambda argv: (1, "Error: not signed in\n")
    post(client, "/setup/profile")
    wait_tasks(client)
    page = client.get("/setup").text
    assert "check that you&#39;re signed in to Claude" in page
    assert "Error: not signed in" in page  # the log, under "Show what happened"


def test_profile_needs_a_cv_first(client: TestClient, system: FakeSystem) -> None:
    response = post(client, "/setup/profile")
    assert "notice=no-cv" in response.headers["location"]
    assert system.started == []


def test_skipping_the_questions_runs_nothing(client: TestClient, system: FakeSystem, demo_root: Path) -> None:
    (demo_root / "profile" / "app-questions.json").write_text(
        json.dumps({"questions": [{"question": "Why?"}]}), encoding="utf-8"
    )
    assert step_states(client)["questions"] != "done"
    response = post(client, "/setup/answers", {"action": "skip"})
    assert "notice=skipped" in response.headers["location"]
    assert system.started == []
    assert step_states(client)["questions"] == "done"


def test_answers_are_saved_and_added_by_claude(
    client: TestClient, system: FakeSystem, demo_root: Path
) -> None:
    (demo_root / "profile" / "app-questions.json").write_text(
        json.dumps({"questions": [{"question": "Why?"}, {"question": "Where?"}]}), encoding="utf-8"
    )
    system.behaviour = _profile_writer(demo_root, "finish")
    post(client, "/setup/answers", {"action": "finish", "q1": "Because.", "q2": "x" * 5000, "q9": "ignored"})
    wait_tasks(client)
    answers = json.loads((demo_root / "profile" / "app-answers.json").read_text(encoding="utf-8"))
    assert answers == {"q1": "Because.", "q2": "x" * 2000}
    assert system.started[0][2] == "/app-profile finish"
    assert step_states(client)["questions"] == "done"


def test_a_running_task_blocks_another(client: TestClient, system: FakeSystem, demo_root: Path) -> None:
    tasks = demo_root / "runs" / "app-tasks"
    tasks.mkdir(parents=True)
    (tasks / "check.json").write_text(
        json.dumps({"kind": "check", "status": "running", "started": "2026-11-27T10:00:00", "pid": 99}),
        encoding="utf-8",
    )
    system.alive = True
    assert "notice=busy" in post(client, "/setup/test-search").headers["location"]
    busy_page = client.get("/setup").text
    # Progress is checked quietly; a full-page refresh is only the fallback without JavaScript.
    assert 'fetch("/api/state"' in busy_page
    assert '<noscript><meta http-equiv="refresh" content="5"></noscript>' in busy_page
    assert busy_page.count('http-equiv="refresh"') == 1
    system.alive = False  # the process is gone: the dashboard says so instead of waiting forever
    assert "closed while this was running" in client.get("/setup").text


def test_check_lists_what_to_fix(client: TestClient, system: FakeSystem) -> None:
    items = [
        {"status": "OK", "check": "Python", "detail": "", "fix": ""},
        {"status": "FAIL", "check": "Bun (job-site tools)", "detail": "not found", "fix": "Run Install.bat"},
    ]
    system.behaviour = lambda argv: (1, json.dumps(items))
    post(client, "/setup/check")
    wait_tasks(client)
    page = client.get("/setup").text
    assert "Bun (job-site tools)" in page
    assert "Run Install.bat" in page
    assert step_states(client)["check"] != "done"

    system.behaviour = lambda argv: (0, json.dumps(items[:1]))
    post(client, "/setup/check")
    wait_tasks(client)
    assert step_states(client)["check"] == "done"


def test_test_search_runs_the_practice_run_script(client: TestClient, system: FakeSystem) -> None:
    post(client, "/setup/test-search")
    wait_tasks(client)
    argv = system.started[0]
    assert argv[-2].endswith("run-daily.ps1")
    assert argv[-1] == "-DryRun"
    assert step_states(client)["test"] == "done"


def test_start_switches_to_drafting_and_schedules(
    client: TestClient, system: FakeSystem, demo_root: Path
) -> None:
    config = demo_root / "profile" / "config.yaml"
    config.write_text(
        config.read_text(encoding="utf-8").replace("mode: draft", "mode: dry_run"), encoding="utf-8"
    )
    post(client, "/setup/start")
    wait_tasks(client)
    assert system.started[0][-1].endswith("schedule.ps1")
    assert yaml.safe_load(config.read_text(encoding="utf-8"))["run"]["mode"] == "draft"
    system.scheduled = True
    assert step_states(client)["daily"] == "done"

    post(client, "/setup/pause")
    wait_tasks(client)
    assert system.started[1][-1] == "-Remove"


def test_cross_site_posts_are_refused(client: TestClient, system: FakeSystem) -> None:
    response = client.post("/setup/start", headers={"Origin": "http://evil.example"}, follow_redirects=False)
    assert response.status_code == 403
    assert system.started == []


def test_tour_anchors_exist(client: TestClient) -> None:
    """docs/TUTORIAL-HOOKS.md promises these; the guided tour points at them."""
    pages = {
        "/setup": ["setup-claude", "setup-cv", "setup-daily", "setup-cv-upload", "nav-setup"],
        "/": ["overview-counts", "overview-best-matches", "overview-sync"],
        "/to-apply": ["to-apply-list", "job-open-posting", "job-cv", "job-mark-applied", "job-mark-skip"],
        "/applications": ["applications-list", "application-status"],
        "/runs": ["runs-list", "runs-open-log"],
        "/settings": ["settings-form", "settings-search", "settings-save"],
    }
    for url, anchors in pages.items():
        text = client.get(url).text
        assert 'id="tour-root" data-state-url="/api/state"' in text
        for anchor in anchors:
            assert f'data-tour="{anchor}"' in text, (url, anchor)


def test_settings_step_needs_a_save_from_the_page(client: TestClient) -> None:
    # The profile build pre-fills the settings, but she still has to look at them and save once.
    assert step_states(client)["settings"] != "done"
    from app import config_form

    post(client, "/settings", config_form.form_values(config_form.current()))
    assert step_states(client)["settings"] == "done"


def test_check_speaks_in_page_steps_not_commands(client: TestClient, system: FakeSystem) -> None:
    items = [
        {
            "status": "WARN",
            "check": "Daily schedule",
            "detail": "not scheduled yet",
            "fix": "double-click 'Schedule daily run.bat'",
        },
        {
            "status": "FAIL",
            "check": "Your profile",
            "detail": "not set up yet",
            "fix": "Open Claude in this folder and run /setup",
        },
        {
            "status": "WARN",
            "check": "Tracker spreadsheet",
            "detail": "x.xlsx does not exist yet",
            "fix": "python tools/pipeline.py init-tracker",
        },
    ]
    system.behaviour = lambda argv: (1, json.dumps(items))
    post(client, "/setup/check")
    wait_tasks(client)
    page = client.get("/setup").text
    assert "Schedule daily run.bat" not in page
    assert "run /setup" not in page
    assert "init-tracker" not in page
    assert "Do steps 2 to 4 on this page" in page
    assert "Open Settings and press Save: that creates it." in page


def test_building_again_starts_the_questions_fresh(client: TestClient, demo_root: Path) -> None:
    profile = demo_root / "profile"
    (profile / "app-questions.json").write_text(
        json.dumps({"questions": [{"question": "Old?"}]}), encoding="utf-8"
    )
    (profile / "app-answers.json").write_text(json.dumps({"q1": "old answer"}), encoding="utf-8")
    upload(client, PDF)
    post(client, "/setup/profile")
    wait_tasks(client)
    assert not (profile / "app-questions.json").exists()
    assert not (profile / "app-answers.json").exists()


def _running(demo_root: Path, kind: str) -> None:
    tasks = demo_root / "runs" / "app-tasks"
    tasks.mkdir(parents=True, exist_ok=True)
    (tasks / f"{kind}.json").write_text(
        json.dumps({"kind": kind, "status": "running", "started": "2026-11-27T17:27:38", "pid": 99}),
        encoding="utf-8",
    )


def test_a_build_still_running_is_not_done_even_if_the_profile_file_exists(
    client: TestClient, system: FakeSystem, demo_root: Path
) -> None:
    # The demo's CLAUDE.md is filled in, as Claude writes it early in a real build.
    upload(client, PDF)
    system.alive = True
    _running(demo_root, "profile-build")
    states = step_states(client)
    assert states["profile"] == "current"
    assert states["questions"] == "todo"  # the questions are written at the end of the build
    page = client.get("/setup").text
    assert "Your profile is ready." not in page


def test_a_locked_button_says_why_and_links_to_the_step(
    client: TestClient, system: FakeSystem, demo_root: Path
) -> None:
    system.alive = True
    _running(demo_root, "profile-build")
    page = client.get("/setup").text
    check = page[page.index('id="step-check"') :]
    check = check[: check.index("</li>")]
    assert 'data-tour="setup-check-run"' in check
    assert 'disabled aria-describedby="why-check"' in check
    assert "Wait for step 3, “Build your profile”, to finish." in check
    assert '<a href="#step-profile">Go to step 3</a>' in check


def test_without_claude_the_reason_points_to_step_1(client: TestClient, system: FakeSystem) -> None:
    system.trusted = False
    page = client.get("/setup").text
    test_step = page[page.index('id="step-test"') :]
    assert "Connect your Claude account first (step 1)." in test_step[: test_step.index("</li>")]
    assert '<a href="#step-claude">Go to step 1</a>' in test_step
