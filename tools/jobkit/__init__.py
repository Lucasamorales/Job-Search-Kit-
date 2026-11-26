"""Job Search Kit: the daily-run pipeline helpers (config, tracker, dedup, run log)."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(os.environ.get("JOBKIT_ROOT") or Path(__file__).resolve().parent.parent.parent)
