"""Safe file writes: atomic replace, rotating backups, and a run lock."""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from . import ROOT

RUNS_DIR = ROOT / "runs"
LOCK_PATH = RUNS_DIR / ".lock"
LOCK_STALE_SECONDS = 4 * 3600


class Locked(Exception):
    pass


def atomic_write_text(path: Path, text: str, newline: str | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline=newline) as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def atomic_write_json(path: Path, data) -> None:
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def backup(path: Path, keep: int, folder: Path | None = None) -> Path | None:
    """Copy `path` into runs/backups/ with a timestamp; keep the newest `keep` copies."""
    if not path.exists() or keep <= 0:
        return None
    folder = folder or RUNS_DIR / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = folder / f"{path.stem}-{stamp}{path.suffix}"
    shutil.copy2(path, dest)
    copies = sorted(folder.glob(f"{path.stem}-*{path.suffix}"))
    for old in copies[:-keep]:
        old.unlink(missing_ok=True)
    return dest


@contextmanager
def run_lock(name: str = "pipeline"):
    """One writer at a time for the tracker, the CSV and pipeline.json files."""
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    if LOCK_PATH.exists() and time.time() - LOCK_PATH.stat().st_mtime > LOCK_STALE_SECONDS:
        LOCK_PATH.unlink(missing_ok=True)
    try:
        fd = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        holder = LOCK_PATH.read_text(encoding="utf-8", errors="ignore").strip()
        raise Locked(f"another step is writing the tracker right now ({holder}); try again in a minute") from exc
    try:
        os.write(fd, f"{name} pid {os.getpid()} since {dt.datetime.now():%H:%M}".encode())
        os.close(fd)
        yield
    finally:
        LOCK_PATH.unlink(missing_ok=True)
