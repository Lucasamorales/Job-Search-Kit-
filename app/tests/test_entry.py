"""The `python -m app` entry point."""

from __future__ import annotations

import importlib.util

import pytest

from app import __main__ as entry


def test_missing_packages_are_named_with_the_fix(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    real = importlib.util.find_spec

    def without_uvicorn(name: str, package: str | None = None) -> object:
        return None if name == "uvicorn" else real(name, package)

    monkeypatch.setattr(importlib.util, "find_spec", without_uvicorn)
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
