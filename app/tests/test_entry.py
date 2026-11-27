"""The `python -m app` entry point."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import __main__ as entry
from app.demo import build_demo_workspace


def test_missing_packages_are_named_with_the_fix(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    real = importlib.util.find_spec

    def without_uvicorn(name: str, package: str | None = None) -> object:
        return None if name == "uvicorn" else real(name, package)

    def must_not_serve(*_args: object) -> None:
        raise AssertionError("the server started although a package is missing")

    monkeypatch.setattr(importlib.util, "find_spec", without_uvicorn)
    monkeypatch.setattr("app.serving.serve", must_not_serve)
    monkeypatch.setenv("JOBKIT_UI_PORT", "0")
    assert entry.main(["--no-browser"]) == 1
    err = capsys.readouterr().err
    assert "uvicorn" in err
    assert "Install.bat" in err


def test_invalid_settings_stop_before_starting(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("JOBKIT_UI_PORT", "not-a-port")
    assert entry.main(["--no-browser"]) == 2
    assert "JOBKIT_UI_PORT" in capsys.readouterr().err


def test_a_second_start_of_the_same_kit_just_opens_the_page(
    monkeypatch: pytest.MonkeyPatch, live_url: str, demo_root: Path
) -> None:
    opened: list[str] = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    monkeypatch.setenv("JOBKIT_ROOT", str(demo_root))
    monkeypatch.setenv("JOBKIT_UI_PORT", live_url.rsplit(":", 1)[1])
    assert entry.main([]) == 0
    assert opened == [live_url + "/"]


def test_a_port_held_by_something_else_is_reported(
    monkeypatch: pytest.MonkeyPatch, live_url: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other_kit = build_demo_workspace(tmp_path / "other")  # same app, different folder: not ours
    opened: list[str] = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    monkeypatch.setenv("JOBKIT_ROOT", str(other_kit))
    monkeypatch.setenv("JOBKIT_UI_PORT", live_url.rsplit(":", 1)[1])
    assert entry.main([]) == 1
    assert "is busy" in capsys.readouterr().err
    assert opened == []


def test_without_a_console_problems_go_to_a_log_and_a_message_box(
    monkeypatch: pytest.MonkeyPatch, demo_root: Path
) -> None:
    shown: list[str] = []
    monkeypatch.setattr(entry, "show_message", shown.append)
    monkeypatch.setattr(sys, "stderr", None)  # what pythonw gives a program
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setenv("JOBKIT_ROOT", str(demo_root))
    monkeypatch.setenv("JOBKIT_UI_PORT", "not-a-port")
    try:
        assert entry.main(["--no-browser"]) == 2
    finally:
        sys.stderr.close()
    assert len(shown) == 1
    assert "JOBKIT_UI_PORT" in shown[0]
    assert "JOBKIT_UI_PORT" in entry.log_file(demo_root).read_text(encoding="utf-8")


def test_the_dashboard_log_is_kept_small(tmp_path: Path) -> None:
    log = entry.log_file(tmp_path)
    log.parent.mkdir(parents=True)
    log.write_text("x" * (entry.LOG_LIMIT_BYTES + 1), encoding="utf-8")
    entry.open_log_stream(tmp_path).close()
    assert log.stat().st_size == 0
    assert log.with_suffix(".log.1").stat().st_size == entry.LOG_LIMIT_BYTES + 1


class _FakeServer:
    should_exit = False


def test_close_the_app_stops_the_server(client: TestClient) -> None:
    server = _FakeServer()
    client.app.state.server = server  # type: ignore[attr-defined]
    response = client.post("/quit", headers={"Origin": "http://127.0.0.1"})
    assert response.status_code == 200
    assert "The Job Search Kit has stopped" in response.text
    assert 'data-tour="close-app"' not in response.text  # nothing left to close
    assert server.should_exit is True


def test_another_site_cannot_close_the_app(client: TestClient) -> None:
    server = _FakeServer()
    client.app.state.server = server  # type: ignore[attr-defined]
    response = client.post("/quit", headers={"Origin": "http://evil.example"})
    assert response.status_code == 403
    assert server.should_exit is False


def test_every_page_offers_close_the_app(client: TestClient) -> None:
    for url in ("/", "/setup", "/to-apply", "/settings"):
        assert 'action="/quit"' in client.get(url).text, url
