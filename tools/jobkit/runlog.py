"""Run log (runs/<date>-<time>.json), missed-day detection, Gmail sync state, rules hash."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

from . import ROOT
from .io_util import RUNS_DIR, atomic_write_json

STATE_PATH = RUNS_DIR / "state.json"
RULE_FILES = [
    "profile/config.yaml",
    ".claude/skills/job-application-assistant/01-candidate-profile.md",
    ".claude/skills/job-application-assistant/03-writing-style.md",
    ".claude/skills/job-application-assistant/04-job-evaluation.md",
    ".claude/skills/job-application-assistant/05-cv-templates.md",
    ".claude/skills/job-application-assistant/06-cover-letter-templates.md",
]


def _state() -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except ValueError:
            pass
    return {"current_run": None, "last_ok_run": None, "gmail": {"last_checked": None, "seen_ids": []}}


def _save_state(state: dict) -> None:
    atomic_write_json(STATE_PATH, state)


def start(mode: str) -> dict:
    """Open a run. Returns what the run needs to know: last good run, missed days, Gmail lookback."""
    state = _state()
    now = dt.datetime.now()
    run_id = now.strftime("%Y-%m-%d-%H%M")
    unfinished = state.get("current_run")
    last_ok = state.get("last_ok_run")
    missed = 0
    if last_ok:
        gap = (now.date() - dt.date.fromisoformat(last_ok[:10])).days
        missed = max(gap - 1, 0)
    state["current_run"] = {"id": run_id, "started": now.isoformat(timespec="seconds"), "mode": mode}
    _save_state(state)
    record = {"id": run_id, "started": now.isoformat(timespec="seconds"), "mode": mode, "status": "running",
              "previous_unfinished": unfinished, "missed_days": missed}
    atomic_write_json(RUNS_DIR / f"{run_id}.json", record)
    gmail_since = (state.get("gmail") or {}).get("last_checked") or (now.date() - dt.timedelta(days=7)).isoformat()
    return {"run_id": run_id, "last_ok_run": last_ok, "missed_days": missed,
            "previous_run_unfinished": unfinished, "gmail_since": gmail_since[:10]}


def finish(status: str, summary: dict | None = None) -> dict:
    state = _state()
    cur = state.get("current_run")
    if not cur:
        raise ValueError("no run is open; call `run start` first")
    path = RUNS_DIR / f"{cur['id']}.json"
    record = json.loads(path.read_text(encoding="utf-8")) if path.exists() else dict(cur)
    record.update({"status": status, "finished": dt.datetime.now().isoformat(timespec="seconds"),
                   "summary": summary or {}})
    atomic_write_json(path, record)
    state["current_run"] = None
    if status == "ok":
        state["last_ok_run"] = record["finished"]
    _save_state(state)
    return record


def recent(n: int = 7) -> list[dict]:
    out = []
    for p in sorted(RUNS_DIR.glob("20*.json"), reverse=True)[:n]:
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except ValueError:
            continue
    return out


def gmail_seen(ids: list[str], checked_on: str | None = None) -> dict:
    state = _state()
    g = state.setdefault("gmail", {"last_checked": None, "seen_ids": []})
    seen = list(dict.fromkeys((g.get("seen_ids") or []) + [i for i in ids if i]))[-2000:]
    g["seen_ids"] = seen
    g["last_checked"] = checked_on or dt.date.today().isoformat()
    _save_state(state)
    return {"seen": len(seen), "last_checked": g["last_checked"]}


def gmail_is_seen(message_id: str) -> bool:
    return message_id in set((_state().get("gmail") or {}).get("seen_ids") or [])


def rules_hash() -> str:
    """Changes whenever the settings or the profile/writing rules change (Step 0b re-checks drafts only then)."""
    h = hashlib.sha256()
    for rel in RULE_FILES:
        p = ROOT / rel
        h.update(rel.encode())
        h.update(p.read_bytes() if p.exists() else b"-")
    return h.hexdigest()[:16]
