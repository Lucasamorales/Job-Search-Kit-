"""Job Search Kit: the daily-run pipeline helpers (config, tracker, dedup, run log)."""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent.parent


def root() -> Path:
    """The kit folder. Read on every call so tests and the dashboard can point it elsewhere (JOBKIT_ROOT)."""
    return Path(os.environ.get("JOBKIT_ROOT") or DEFAULT_ROOT)
