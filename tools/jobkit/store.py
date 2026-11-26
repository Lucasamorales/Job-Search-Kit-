"""Per-job records (documents/applications/<folder>/pipeline.json), the framework's
tracker CSV (job_search_tracker.csv), and learned company aliases.

pipeline.json is the kit's record of one drafted job. job_search_tracker.csv is the
framework's own tracker (written by /apply and /outcome); the kit only moves a row's
status off `drafted` and appends a note, never rewrites other columns.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import sys
from pathlib import Path

from . import ROOT
from .io_util import atomic_write_json, atomic_write_text
from .textnorm import norm_company, norm_role, same_company, similar_role

APPS_DIR = ROOT / "documents" / "applications"
CSV_PATH = ROOT / "job_search_tracker.csv"
ALIASES_PATH = ROOT / "profile" / "company_aliases.json"

# Framework tracker vocabulary (.claude/commands/outcome.md "Tracker status vocabulary")
CSV_FINAL = {"hired", "rejected", "no_response", "no response", "offer_declined", "offer declined", "withdrawn"}
CSV_SENT = {"applied", "interview", "offer", "hired", "rejected", "no_response", "no response",
            "offer_declined", "offer declined"}
# Kit statuses for pipeline.json
KIT_STATUSES = {"drafted", "applied", "interview", "offer", "rejected", "withdrawn", "skipped", "duplicate"}
SENT_STATUSES = {"applied", "interview", "offer", "rejected"}


def today() -> dt.date:
    return dt.date.today()


def parse_date(value) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(value or ""))
    if not m:
        return None
    try:
        return dt.date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return None


# ---------------------------------------------------------------- aliases

def load_aliases() -> dict[str, str]:
    if not ALIASES_PATH.exists():
        return {}
    try:
        data = json.loads(ALIASES_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): str(v) for k, v in (data.get("aliases") or {}).items()}


def add_alias(name: str, same_as: str) -> tuple[str, str]:
    aliases = load_aliases()
    key, target = norm_company(name), norm_company(same_as, aliases)
    if not key or not target or key == target:
        raise ValueError("give two different company names")
    aliases[key] = target
    atomic_write_json(ALIASES_PATH, {"aliases": dict(sorted(aliases.items()))})
    return key, target


# ---------------------------------------------------------------- pipeline.json

def load_jobs() -> list[tuple[Path, dict]]:
    out = []
    for p in sorted(APPS_DIR.glob("*/pipeline.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"warning: skipped unreadable {p.relative_to(ROOT)}: {exc}", file=sys.stderr)
            continue
        if isinstance(data, dict):
            data.setdefault("id", p.parent.name)
            out.append((p, data))
    return out


def save_job(path: Path, data: dict) -> None:
    atomic_write_json(path, data)


def find_job(job_id: str) -> tuple[Path, dict] | None:
    p = APPS_DIR / job_id / "pipeline.json"
    if not p.exists():
        return None
    return p, json.loads(p.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- tracker CSV

def read_csv() -> tuple[list[str], list[dict]]:
    if not CSV_PATH.exists():
        return [], []
    raw = CSV_PATH.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    reader = csv.DictReader(io.StringIO(text, newline=""))
    return list(reader.fieldnames or []), list(reader)


def set_csv_status(company: str, role: str, status: str, note: str) -> bool:
    """Move the matching open `drafted` row to `status` and append `note`. Other columns untouched."""
    fields, rows = read_csv()
    if not fields or "status" not in fields:
        return False
    aliases = load_aliases()
    changed = False
    for r in rows:
        if (same_company(r.get("company", ""), company, aliases)
                and norm_role(r.get("role", "")) == norm_role(role)
                and (r.get("status") or "").strip().lower() == "drafted"):
            r["status"] = status
            notes = (r.get("notes") or "").rstrip("; ")
            r["notes"] = f"{notes}; {note}" if notes else note
            changed = True
    if changed:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=fields, lineterminator="\r\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
        atomic_write_text(CSV_PATH, buf.getvalue(), newline="")
    return changed


def csv_status(company: str, role: str) -> str | None:
    _, rows = read_csv()
    aliases = load_aliases()
    for r in rows:
        if same_company(r.get("company", ""), company, aliases) and norm_role(r.get("role", "")) == norm_role(role):
            return (r.get("status") or "").strip().lower()
    return None


def effective_status(job: dict) -> str:
    """pipeline.json wins once it has moved past drafted; otherwise a newer CSV status (e.g. /outcome) wins."""
    own = (job.get("status") or "drafted").lower()
    if own != "drafted":
        return own
    status = csv_status(job.get("company", ""), job.get("role", ""))
    if status and status not in ("drafted", ""):
        return {"no response": "rejected", "no_response": "rejected", "hired": "offer",
                "offer declined": "withdrawn", "offer_declined": "withdrawn"}.get(status, status)
    return own


# ---------------------------------------------------------------- history + check

def history(extra_rows: list[dict] | None = None) -> list[dict]:
    """Every application known: CSV rows, pipeline.json records, and hand-added tracker rows."""
    rows: list[dict] = []
    _, csv_rows = read_csv()
    for r in csv_rows:
        rows.append({"date": parse_date(r.get("date")), "company": r.get("company", ""), "role": r.get("role", ""),
                     "status": (r.get("status") or "").strip().lower(), "source": "csv", "id": None})
    for p, d in load_jobs():
        status = effective_status(d)
        date = parse_date(d.get("applied_on")) if status in SENT_STATUSES else parse_date(d.get("drafted"))
        rows.append({"date": date, "company": d.get("company", ""), "role": d.get("role", ""),
                     "status": status, "source": "pipeline", "id": p.parent.name})
    rows.extend(extra_rows or [])
    return rows


def company_heads_up(job_id: str | None, company: str, extra_rows: list[dict] | None = None) -> str | None:
    """'You already applied to X for Y (date).' for the latest SENT application to this company, other than job_id."""
    aliases = load_aliases()
    sent = [h for h in history(extra_rows)
            if h.get("id") != job_id and h["status"] in SENT_STATUSES | CSV_SENT and h["date"]
            and same_company(h["company"], company, aliases)]
    if not sent:
        return None
    s = max(sent, key=lambda h: h["date"])
    return f"You already applied to {s['company']} for \"{s['role']}\" ({s['date']})."


def check(company: str, role: str, cfg: dict, extra_rows: list[dict] | None = None, now: dt.date | None = None) -> dict:
    """ok / defer / skip for a candidate job, by the rules in config `filters` and `dedup`."""
    now = now or today()
    aliases = load_aliases()
    threshold = float(cfg["dedup"]["role_similarity"])
    f = cfg["filters"]
    hits = [h for h in history(extra_rows) if same_company(h["company"], company, aliases)]
    for h in hits:
        if h["status"] == "duplicate":
            continue
        if norm_role(h["role"]) == norm_role(role) or similar_role(h["role"], role, threshold):
            return {"decision": "skip", "reason": f"already tracked: {h['company']} / {h['role']} ({h['status'] or 'no status'}, {h['date']})"}
    for h in hits:
        if h["status"] == "rejected" and h["date"] and (now - h["date"]).days <= f["rejection_cooldown_days"]:
            return {"decision": "skip", "reason": f"{h['company']} turned you down on {h['date']} (role: {h['role']})"}
    if f.get("block_company_while_draft_waiting"):
        waiting = [h for h in hits if h["status"] == "drafted"]
        if waiting:
            return {"decision": "defer", "reason": f"a draft for {waiting[0]['company']} ({waiting[0]['role']}) is still waiting for you"}
    sent = [h for h in hits if h["status"] in SENT_STATUSES | CSV_SENT and h["date"]]
    recent = [h for h in sent if (now - h["date"]).days < f["company_cooldown_days"]]
    if recent:
        last = max(h["date"] for h in recent)
        free_on = last + dt.timedelta(days=f["company_cooldown_days"])
        return {"decision": "defer", "reason": f"you applied to {recent[0]['company']} on {last}; wait until {free_on}",
                "free_on": str(free_on)}
    heads_up = company_heads_up(None, company, extra_rows)
    out = {"decision": "ok", "reason": "no conflicting applications"}
    if heads_up:
        out["heads_up"] = heads_up
    return out
