"""Gate-level behaviour: settings validation, local-only access, same-origin writes, errors, logging."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from app.logs import JsonFormatter, request_id
from app.server import create_app
from app.settings import AppSettings, SettingsError, load_settings


def test_settings_defaults_point_at_this_kit() -> None:
    settings = load_settings({})
    assert settings.host == "127.0.0.1"
    assert settings.port == 8765
    assert (settings.root / "config" / "config.example.yaml").is_file()


@pytest.mark.parametrize(
    ("env", "fragment"),
    [
        ({"JOBKIT_UI_HOST": "192.168.1.20"}, "JOBKIT_UI_HOST"),
        ({"JOBKIT_UI_PORT": "99999"}, "JOBKIT_UI_PORT"),
        ({"JOBKIT_UI_PORT": "abc"}, "JOBKIT_UI_PORT"),
        ({"JOBKIT_ROOT": "C:/definitely/not/here"}, "JOBKIT_ROOT"),
        ({"JOBKIT_UI_LOG_LEVEL": "LOUD"}, "JOBKIT_UI_LOG_LEVEL"),
    ],
)
def test_bad_settings_fail_fast_naming_the_variable(env: dict[str, str], fragment: str) -> None:
    with pytest.raises(SettingsError, match=fragment):
        load_settings(env)


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Request-ID"]


def test_foreign_host_header_is_refused(client: TestClient) -> None:
    response = client.get("/health", headers={"Host": "evil.example"})
    assert response.status_code == 400


def test_cross_origin_write_is_refused(client: TestClient) -> None:
    for headers in ({}, {"Origin": "http://evil.example"}, {"Referer": "http://evil.example/page"}):
        response = client.post("/health", headers=headers)
        assert response.status_code == 403, headers


def test_same_origin_write_passes_the_guard(client: TestClient) -> None:
    # /health has no POST handler, so getting past the guard shows up as 405, not 403.
    response = client.post("/health", headers={"Origin": "http://127.0.0.1"})
    assert response.status_code == 405


def test_unexpected_errors_render_the_error_page_with_a_reference(demo_root: Path) -> None:
    app = create_app(AppSettings(root=demo_root))
    boom = APIRouter()

    @boom.get("/boom")
    async def explode() -> None:
        raise RuntimeError("disk on fire")

    app.include_router(boom)
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as c:
        response = c.get("/boom")
    assert response.status_code == 500
    assert "disk on fire" in response.text
    assert response.headers["X-Request-ID"] in response.text


def test_unknown_page_is_a_friendly_404(client: TestClient) -> None:
    response = client.get("/no-such-page")
    assert response.status_code == 404
    assert "Back to the overview" in response.text


def test_log_lines_are_json_with_the_request_id() -> None:
    token = request_id.set("abc123")
    try:
        record = logging.makeLogRecord(
            {"msg": "hello %s", "args": ("world",), "levelname": "INFO", "path": "/x"}
        )
        line = json.loads(JsonFormatter().format(record))
    finally:
        request_id.reset(token)
    assert line["msg"] == "hello world"
    assert line["request_id"] == "abc123"
    assert line["path"] == "/x"


def test_log_lines_drop_terminal_colour_duplicates() -> None:
    record = logging.makeLogRecord({"msg": "Started", "color_message": "\x1b[36mStarted\x1b[0m"})
    line = json.loads(JsonFormatter().format(record))
    assert "color_message" not in line
