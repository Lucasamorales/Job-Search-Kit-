"""Dashboard settings, read from environment variables and validated once at startup."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

DEFAULT_ROOT = Path(__file__).resolve().parent.parent


class SettingsError(Exception):
    """A setting is missing or invalid; the message says which one and how to fix it."""


class AppSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    host: str = Field(default="127.0.0.1", description="Interface to listen on")
    port: int = Field(default=8765, ge=1, le=65535)
    root: Path = Field(default=DEFAULT_ROOT, description="The Job Search Kit folder")
    log_level: str = Field(default="INFO")
    # The demo serves a throwaway copy, while the kit's scripts always act on their own folder, so in
    # the demo every button that starts a program would touch the real kit. They are refused instead.
    demo: bool = False

    @field_validator("host")
    @classmethod
    def _local_only(cls, value: str) -> str:
        # The dashboard reads personal files and has no login, so it never listens beyond this computer.
        if value not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("must be 127.0.0.1, localhost or ::1 (the dashboard is for this computer only)")
        return value

    @field_validator("root")
    @classmethod
    def _kit_folder(cls, value: Path) -> Path:
        resolved = value.expanduser().resolve()
        if not (resolved / "config" / "config.example.yaml").is_file():
            raise ValueError(
                f"{resolved} is not a Job Search Kit folder (config/config.example.yaml is missing)"
            )
        return resolved

    @field_validator("log_level")
    @classmethod
    def _level(cls, value: str) -> str:
        level = value.upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
            raise ValueError("must be DEBUG, INFO, WARNING or ERROR")
        return level


ENV_NAMES = {
    "host": "JOBKIT_UI_HOST",
    "port": "JOBKIT_UI_PORT",
    "root": "JOBKIT_ROOT",
    "log_level": "JOBKIT_UI_LOG_LEVEL",
}


def load_settings(env: Mapping[str, str] | None = None) -> AppSettings:
    """Build settings from the environment; raise SettingsError naming the bad variable."""
    source = os.environ if env is None else env
    values = {field: source[name] for field, name in ENV_NAMES.items() if source.get(name)}
    try:
        return AppSettings.model_validate(values)
    except ValidationError as exc:
        problems = []
        for err in exc.errors():
            field = str(err["loc"][0]) if err["loc"] else "?"
            problems.append(f"{ENV_NAMES.get(field, field)}: {err['msg']}")
        raise SettingsError("Invalid dashboard settings:\n- " + "\n- ".join(problems)) from exc
