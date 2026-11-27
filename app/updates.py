"""Is a newer Job Search Kit out? Asked of GitHub at most once a day, only by an installed copy.

The installer writes the version into VERSION. A copy without it (a developer's checkout, the tests)
never checks. The request carries no personal data: it reads the public "latest release" of the kit.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import re
import threading
from pathlib import Path
from typing import Any

from jobkit.io_util import atomic_write_json

from app.system import System

log = logging.getLogger("app.updates")

REPO = "Lucasamorales/Job-Search-Kit-"
DOWNLOAD = f"https://github.com/{REPO}/releases/latest/download/JobSearchKit-Setup.exe"
CHECK_EVERY = dt.timedelta(hours=24)
_running = threading.Lock()


def current_version(root: Path) -> str | None:
    path = root / "VERSION"
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8").strip()
    return text or None


def _numbers(version: str) -> tuple[int, ...] | None:
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", version.strip())
    return tuple(int(n) for n in match.groups()) if match else None


def is_newer(latest: str, current: str) -> bool:
    new, old = _numbers(latest), _numbers(current)
    return new is not None and old is not None and new > old


def _cache_path(root: Path) -> Path:
    return root / "runs" / "update-check.json"


def cached(root: Path) -> dict[str, Any]:
    try:
        data = json.loads(_cache_path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _due(root: Path, now: dt.datetime) -> bool:
    try:
        last = dt.datetime.fromisoformat(str(cached(root).get("checked", "")))
    except ValueError:
        return True
    return now - last >= CHECK_EVERY


def refresh(root: Path, system: System, now: dt.datetime | None = None) -> None:
    """Ask GitHub for the latest version if a day has passed; remember the answer."""
    now = now or dt.datetime.now()
    if current_version(root) is None or not _due(root, now):
        return
    if not _running.acquire(blocking=False):
        return
    try:
        latest = system.latest_release()
        entry: dict[str, Any] = {"checked": now.isoformat(timespec="seconds")}
        if latest is not None:
            entry["latest"] = latest
        else:
            entry = {**cached(root), **entry}  # offline: keep the last known answer, try again tomorrow
        atomic_write_json(_cache_path(root), entry)
        log.info("update check", extra={"latest": latest})
    finally:
        _running.release()


def refresh_in_background(root: Path, system: System) -> None:
    if current_version(root) is not None and _due(root, dt.datetime.now()):
        threading.Thread(target=refresh, args=(root, system), name="update-check", daemon=True).start()


def available(root: Path) -> tuple[str, str] | None:
    """(new version, the version installed) when a newer one is out."""
    current = current_version(root)
    latest = str(cached(root).get("latest", ""))
    if current and latest and is_newer(latest, current):
        return latest.lstrip("v"), current
    return None
