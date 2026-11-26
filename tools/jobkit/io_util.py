"""Safe file writes: atomic replace, rotating backups, and a run lock."""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import shutil
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from . import root


def runs_dir() -> Path:
    return root() / "runs"


def lock_path() -> Path:
    return runs_dir() / ".lock"


LOCK_STALE_SECONDS = 4 * 3600


class LockedError(Exception):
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


def atomic_write_json(path: Path, data: object) -> None:
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def backup(path: Path, keep: int, folder: Path | None = None) -> Path | None:
    """Copy `path` into runs/backups/ with a timestamp; keep the newest `keep` copies."""
    if not path.exists() or keep <= 0:
        return None
    folder = folder or runs_dir() / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = folder / f"{path.stem}-{stamp}{path.suffix}"
    shutil.copy2(path, dest)
    copies = sorted(folder.glob(f"{path.stem}-*{path.suffix}"))
    for old in copies[:-keep]:
        old.unlink(missing_ok=True)
    return dest


@contextmanager
def run_lock(name: str = "pipeline") -> Iterator[None]:
    """One writer at a time for the tracker, the CSV and pipeline.json files."""
    runs_dir().mkdir(parents=True, exist_ok=True)
    lock = lock_path()
    if lock.exists() and time.time() - lock.stat().st_mtime > LOCK_STALE_SECONDS:
        lock.unlink(missing_ok=True)
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        holder = lock.read_text(encoding="utf-8", errors="ignore").strip()
        raise LockedError(
            f"another step is writing the tracker right now ({holder}); try again in a minute"
        ) from exc
    try:
        os.write(fd, f"{name} pid {os.getpid()} since {dt.datetime.now():%H:%M}".encode())
        os.close(fd)
        yield
    finally:
        lock.unlink(missing_ok=True)


def utf8_stdio() -> None:
    """Windows consoles default to a legacy code page; the CLIs print UTF-8 JSON (company names, accents)."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
