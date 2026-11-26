"""Job Search Kit pipeline helper. Used by /daily-run and /doctor; safe to run by hand.

  python tools/pipeline.py config check            is profile/config.yaml valid?
  python tools/pipeline.py config show             print the merged settings (as JSON)
  python tools/pipeline.py check --company C --role R
                                                   ok / defer / skip for a job (duplicates, cooldowns)
  python tools/pipeline.py candidates [--limit N]  ranked postings that pass the filters, not tracked yet
  python tools/pipeline.py route --url U          the site a job is applied on; does it need an account?
  python tools/pipeline.py folder --company C --role R
                                                   the documents/applications/<folder> name for a job
  python tools/pipeline.py queue                   drafts waiting for you, as JSON
  python tools/pipeline.py init-tracker            create the spreadsheet if it does not exist yet
  python tools/pipeline.py sync [--dry-run]        read your marks from the spreadsheet, then update it
  python tools/pipeline.py mark ID STATUS          applied | skip | interview | offer | rejected | withdrawn
  python tools/pipeline.py alias add NAME SAME_AS  two names for the same employer (recruiter brand vs client)
  python tools/pipeline.py run start|finish ...    open / close a daily run record in runs/
  python tools/pipeline.py status                  the last runs and what is waiting
  python tools/pipeline.py gmail seen ID...        remember Gmail message IDs already handled
  python tools/pipeline.py rules-hash              fingerprint of settings + profile rules

Exit codes: 0 ok, 1 usage or data problem, 2 settings problem, 3 spreadsheet open in Excel,
4 another step holds the lock.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from jobkit import config as cfgmod
from jobkit import runlog, store, tracker
from jobkit.io_util import LockedError, run_lock, utf8_stdio
from jobkit.routing import route_for
from jobkit.textnorm import folder_name, same_company


def out(data: object) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=1, default=str))


def fail(msg: str, code: int = 1) -> int:
    print(json.dumps({"error": msg}, ensure_ascii=False), file=sys.stderr)
    return code


def load_cfg(require: bool = True) -> dict[str, Any]:
    return cfgmod.load(require_file=require)


def cmd_config(a: argparse.Namespace) -> int:
    if a.action == "check":
        cfg = load_cfg()
        out(
            {
                "ok": True,
                "path": str(cfgmod.config_path()),
                "mode": cfg["run"]["mode"],
                "tracker": str(cfgmod.tracker_path(cfg)),
                "backend": cfg["tracker"]["backend"],
            }
        )
    else:
        out(load_cfg())
    return 0


def _sheet_rows(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Hand-added rows from the spreadsheet, so jobs already sent another way are never redrafted."""
    path = cfgmod.tracker_path(cfg)
    if cfg["tracker"]["backend"] != "excel" or not path.exists():
        return []
    import openpyxl

    try:
        wb = openpyxl.load_workbook(path, read_only=False)
    except PermissionError:
        return []
    try:
        return tracker.read_marks(wb)[2]
    finally:
        wb.close()


def cmd_check(a: argparse.Namespace) -> int:
    cfg = load_cfg()
    out(store.check(a.company, a.role, cfg, _sheet_rows(cfg)))
    return 0


def cmd_candidates(a: argparse.Namespace) -> int:
    """Ranked postings that pass the filters and are not already tracked, best first."""
    from jobkit import root

    cfg = load_cfg()
    seen_path = root() / "job_scraper" / "seen_jobs.json"
    if not seen_path.exists():
        out({"candidates": [], "deferred": [], "skipped": [], "note": "no scrape results yet"})
        return 0
    seen = json.loads(seen_path.read_text(encoding="utf-8")).get("seen", {})
    sheet = _sheet_rows(cfg)
    min_score = cfg["filters"]["min_score"]
    aliases = store.load_aliases()
    picked, deferred, skipped = [], [], []
    taken: list[tuple[str, str]] = []
    rows = sorted(
        ((k, v) for k, v in seen.items() if isinstance(v, dict) and v.get("status") == "ranked"),
        key=lambda kv: -(kv[1].get("rank_score") or 0),
    )
    for key, v in rows:
        score = v.get("rank_score") or 0
        if score < min_score:
            break
        if "FAIL" in (str(v.get("location_verdict")), str(v.get("language_gate"))):
            continue
        company, title = v.get("company") or "", v.get("title") or ""
        if any(same_company(c, company, aliases) for c, _ in taken):
            deferred.append(
                {
                    "key": key,
                    "company": company,
                    "title": title,
                    "reason": "another job at this company is picked this run",
                }
            )
            continue
        verdict = store.check(company, title, cfg, sheet)
        item = {
            "key": key,
            "company": company,
            "title": title,
            "url": v.get("url"),
            "score": score,
            "location_verdict": v.get("location_verdict"),
            "gaps": v.get("gaps") or [],
            "guard": v.get("guard"),
            "portal": v.get("portal"),
            "deadline": v.get("deadline"),
        }
        if verdict["decision"] == "ok":
            item["heads_up"] = verdict.get("heads_up")
            picked.append(item)
            taken.append((company, title))
        elif verdict["decision"] == "defer":
            deferred.append({**item, "reason": verdict["reason"]})
        else:
            skipped.append({"key": key, "company": company, "title": title, "reason": verdict["reason"]})
        if len(picked) >= a.limit:
            break
    out({"candidates": picked, "deferred": deferred[:20], "skipped": skipped[:20]})
    return 0


def cmd_route(a: argparse.Namespace) -> int:
    out(route_for(a.url))
    return 0


def cmd_folder(a: argparse.Namespace) -> int:
    try:
        out({"folder": folder_name(a.company, a.role)})
    except ValueError as exc:
        return fail(str(exc))
    return 0


def cmd_queue(_: argparse.Namespace) -> int:
    items = []
    for p, d in store.load_jobs():
        if store.effective_status(d) == "drafted":
            items.append({"id": p.parent.name, **d})
    items.sort(key=lambda d: -(d.get("score") or 0))
    out(items)
    return 0


def cmd_init_tracker(_: argparse.Namespace) -> int:
    cfg = load_cfg()
    path = cfgmod.tracker_path(cfg)
    if cfg["tracker"]["backend"] != "excel":
        out({"created": False, "reason": "tracker.backend is csv; the CSV is written by `sync`"})
        return 0
    try:
        created = tracker.init_workbook(path, int(cfg["tracker"]["backups_to_keep"]))
    except tracker.TrackerLockedError:
        return fail("the spreadsheet is open in Excel; close it and try again", 3)
    out({"created": created, "path": str(path)})
    return 0


def cmd_sync(a: argparse.Namespace) -> int:
    cfg = load_cfg()
    path = cfgmod.tracker_path(cfg)
    try:
        with run_lock("sync"):
            if cfg["tracker"]["backend"] == "excel":
                res = tracker.sync_excel(path, cfg, dry_run=a.dry_run)
            else:
                res = tracker.sync_csv(path, cfg, dry_run=a.dry_run)
    except tracker.TrackerLockedError:
        return fail(
            f"the spreadsheet is open ({path.name}); close it and run `python tools/pipeline.py sync`. "
            "Nothing is lost: every change is saved in the job records.",
            3,
        )
    except LockedError as exc:
        return fail(str(exc), 4)
    out(res)
    return 0


MARKS = {
    "applied": "applied",
    "skip": "skipped",
    "skipped": "skipped",
    "interview": "interview",
    "offer": "offer",
    "rejected": "rejected",
    "withdrawn": "withdrawn",
}


def cmd_mark(a: argparse.Namespace) -> int:
    status = MARKS.get(a.status.lower())
    if not status:
        return fail(f"status must be one of: {', '.join(sorted(MARKS))}")
    found = store.find_job(a.id)
    if not found:
        return fail(f"no job with ID {a.id!r} (see `python tools/pipeline.py queue`)")
    p, d = found
    before = store.effective_status(d)
    try:
        with run_lock("mark"):
            d["status"] = status
            if status in store.SENT_STATUSES and not d.get("applied_on"):
                d["applied_on"] = a.date or dt.date.today().isoformat()
            store.save_job(p, d)
            if before == "drafted" and status in tracker.TO_CSV:
                store.set_csv_status(
                    d.get("company", ""),
                    d.get("role", ""),
                    tracker.TO_CSV[status],
                    f"marked {status} {dt.date.today().isoformat()}",
                )
    except LockedError as exc:
        return fail(str(exc), 4)
    out({"id": a.id, "from": before, "to": status})
    return 0


def cmd_alias(a: argparse.Namespace) -> int:
    if a.action == "list":
        out(store.load_aliases())
        return 0
    if not a.names or len(a.names) != 2:
        return fail('usage: alias add "Name A" "Name B"')
    try:
        key, target = store.add_alias(a.names[0], a.names[1])
    except ValueError as exc:
        return fail(str(exc))
    out({"alias": key, "same_as": target})
    return 0


def cmd_run(a: argparse.Namespace) -> int:
    if a.action == "start":
        cfg = load_cfg()
        info = runlog.start(cfg["run"]["mode"])
        waiting = sum(1 for _, d in store.load_jobs() if store.effective_status(d) == "drafted")
        info.update(
            {
                "mode": cfg["run"]["mode"],
                "waiting": waiting,
                "draft_budget": max(
                    0, min(cfg["volume"]["max_drafts_per_run"], cfg["volume"]["max_waiting"] - waiting)
                ),
                "rules_hash": runlog.rules_hash(),
            }
        )
        out(info)
        return 0
    summary = {}
    if a.summary:
        try:
            summary = json.loads(a.summary)
        except ValueError:
            summary = {"text": a.summary}
    try:
        out(runlog.finish(a.status or "ok", summary))
    except ValueError as exc:
        return fail(str(exc))
    return 0


def cmd_status(a: argparse.Namespace) -> int:
    cfg = load_cfg(require=False)
    waiting = [d for _, d in store.load_jobs() if store.effective_status(d) == "drafted"]
    out(
        {
            "runs": [
                {k: r.get(k) for k in ("id", "mode", "status", "missed_days", "summary")}
                for r in runlog.recent(a.n)
            ],
            "waiting": len(waiting),
            "tracker": str(cfgmod.tracker_path(cfg)),
        }
    )
    return 0


def cmd_gmail(a: argparse.Namespace) -> int:
    if a.action == "seen":
        out(runlog.gmail_seen(a.ids or []))
    else:
        out({i: runlog.gmail_is_seen(i) for i in (a.ids or [])})
    return 0


def cmd_rules_hash(_: argparse.Namespace) -> int:
    out({"rules_hash": runlog.rules_hash()})
    return 0


def main(argv: list[str] | None = None) -> int:
    utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("config")
    c.add_argument("action", choices=["check", "show"])
    c.set_defaults(fn=cmd_config)
    c = sub.add_parser("check")
    c.add_argument("--company", required=True)
    c.add_argument("--role", required=True)
    c.set_defaults(fn=cmd_check)
    c = sub.add_parser("candidates")
    c.add_argument("--limit", type=int, default=5)
    c.set_defaults(fn=cmd_candidates)
    c = sub.add_parser("route")
    c.add_argument("--url", required=True)
    c.set_defaults(fn=cmd_route)
    c = sub.add_parser("folder")
    c.add_argument("--company", required=True)
    c.add_argument("--role", required=True)
    c.set_defaults(fn=cmd_folder)
    sub.add_parser("queue").set_defaults(fn=cmd_queue)
    sub.add_parser("init-tracker").set_defaults(fn=cmd_init_tracker)
    c = sub.add_parser("sync")
    c.add_argument("--dry-run", action="store_true")
    c.set_defaults(fn=cmd_sync)
    c = sub.add_parser("mark")
    c.add_argument("id")
    c.add_argument("status")
    c.add_argument("--date")
    c.set_defaults(fn=cmd_mark)
    c = sub.add_parser("alias")
    c.add_argument("action", choices=["add", "list"])
    c.add_argument("names", nargs="*")
    c.set_defaults(fn=cmd_alias)
    c = sub.add_parser("run")
    c.add_argument("action", choices=["start", "finish"])
    c.add_argument("--status", choices=["ok", "failed", "partial"])
    c.add_argument("--summary")
    c.set_defaults(fn=cmd_run)
    c = sub.add_parser("status")
    c.add_argument("-n", type=int, default=7)
    c.set_defaults(fn=cmd_status)
    c = sub.add_parser("gmail")
    c.add_argument("action", choices=["seen", "is-seen"])
    c.add_argument("ids", nargs="*")
    c.set_defaults(fn=cmd_gmail)
    sub.add_parser("rules-hash").set_defaults(fn=cmd_rules_hash)
    a = ap.parse_args(argv)
    try:
        return int(a.fn(a))
    except cfgmod.ConfigError as exc:
        return fail(str(exc), 2)


if __name__ == "__main__":
    sys.exit(main())
