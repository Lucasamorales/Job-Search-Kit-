"""The spreadsheet: an Excel workbook (or a CSV file) built from the per-job records.

Two-way:
- You mark a row "Applied" or "Skip" in the "To Apply" sheet, or change a Status in
  "Applications". `sync` reads those marks FIRST and writes them into the records.
- Then it rebuilds "To Apply" and updates "Applications".

Columns are found by their header text, never by position, so moving or adding a column
by hand does not shift data. Rows you add by hand in "Applications" (no ID) are kept and
count for duplicate checks.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.cell.cell import Cell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.workbook.workbook import Workbook
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from . import root
from .io_util import atomic_write_text, backup
from .store import (
    CSV_SENT,
    SENT_STATUSES,
    TO_CSV,
    effective_status,
    load_aliases,
    load_jobs,
    parse_date,
    save_job,
    set_csv_status,
)
from .textnorm import same_company, similar_role

CellData = str | int | float | dt.date | None

APPS = "Applications"
TODO = "To Apply"
HOWTO = "How to use"
APPS_HEADERS = [
    "ID",
    "Date",
    "Company",
    "Role",
    "Score",
    "Status",
    "Applied on",
    "Apply via",
    "Posting",
    "CV",
    "Cover letter",
    "Form answers",
    "Contacts",
    "Cold messages",
    "Notes",
]
TODO_HEADERS = [
    "#",
    "Added",
    "Company",
    "Role",
    "Score",
    "Pay",
    "Apply via",
    "What to do",
    "Open",
    "CV",
    "Cover letter",
    "Form answers",
    "Contacts",
    "Cold message",
    "Mark",
    "ID",
]
STATUS_LABELS = {
    "drafted": "Drafted",
    "applied": "Applied",
    "interview": "Interview",
    "offer": "Offer",
    "rejected": "Rejected",
    "withdrawn": "Withdrawn",
    "skipped": "Skipped",
    "duplicate": "Duplicate",
}
LABEL_TO_STATUS = {v.lower(): k for k, v in STATUS_LABELS.items()}
MARK_APPLIED = {"applied", "yes", "y", "done", "sent", "x", "si", "sí", "ja", "oui"}
MARK_SKIP = {"skip", "skipped", "no", "n", "not applying"}
# CSV status the framework tracker gets for each kit status


class TrackerLockedError(Exception):
    """The workbook is open in Excel (Windows locks it)."""


def _abs(rel: str | None) -> Path | None:
    if not rel:
        return None
    p = Path(rel)
    return p if p.is_absolute() else root() / p


def _uri(rel: str | None) -> str | None:
    p = _abs(rel)
    return p.as_uri() if p and p.exists() else None


def contact_text(job: dict[str, Any]) -> str:
    lines = []
    for c in job.get("contacts") or []:
        bits = [c.get("name"), c.get("title"), c.get("email"), c.get("linkedin")]
        line = " · ".join(str(b) for b in bits if b)
        if c.get("email") and c.get("email_guessed"):
            line += " (email guessed, verify)"
        if line:
            lines.append(line)
    return "\n".join(lines)


def what_to_do(job: dict[str, Any], heads_up: str | None) -> str:
    parts = []
    if heads_up:
        parts.append(f"Heads-up: {heads_up}")
    if job.get("todo"):
        parts.append(job["todo"])
    elif job.get("blockers"):
        parts.append("; ".join(job["blockers"]))
    else:
        via = job.get("apply_via") or "the link"
        parts.append(f"Apply on {via} with the CV and cover letter.")
    return " ".join(parts)


# ------------------------------------------------------------------ reading marks


def _header_map(ws: Worksheet) -> dict[str, int]:
    out: dict[str, int] = {}
    for cell in ws[1]:
        if cell.value is not None and cell.column is not None:
            out[str(cell.value).strip()] = cell.column
    return out


def read_marks(wb: Workbook) -> tuple[dict[str, str], dict[str, str], list[dict[str, Any]]]:
    """(marks from To Apply by ID, statuses from Applications by ID, hand-added rows)."""
    marks: dict[str, str] = {}
    statuses: dict[str, str] = {}
    hand_rows: list[dict[str, Any]] = []
    if TODO in wb.sheetnames:
        ws = wb[TODO]
        h = _header_map(ws)
        if "Mark" in h and "ID" in h:
            for r in range(2, ws.max_row + 1):
                jid, mark = ws.cell(r, h["ID"]).value, ws.cell(r, h["Mark"]).value
                if jid and mark:
                    marks[str(jid)] = str(mark).strip().lower()
    if APPS in wb.sheetnames:
        ws = wb[APPS]
        h = _header_map(ws)
        for r in range(2, ws.max_row + 1):
            row = {name: ws.cell(r, col).value for name, col in h.items()}
            get = row.get
            jid, status = get("ID"), get("Status")
            if jid:
                if status:
                    statuses[str(jid)] = str(status).strip().lower()
            elif get("Company"):
                label = str(status or "").strip().lower()
                hand_rows.append(
                    {
                        "date": parse_date(get("Applied on") or get("Date")),
                        "company": str(get("Company")),
                        "role": str(get("Role") or ""),
                        "status": LABEL_TO_STATUS.get(label, label),
                        "source": "sheet",
                        "id": None,
                    }
                )
    return marks, statuses, hand_rows


# ------------------------------------------------------------------ apply marks to records


def apply_marks(
    marks: dict[str, str],
    statuses: dict[str, str],
    hand_rows: list[dict[str, Any]],
    cfg: dict[str, Any],
    dry_run: bool,
) -> dict[str, Any]:
    """Write the user's marks into pipeline.json + the CSV, and drop duplicates of sent applications."""
    today = dt.date.today().isoformat()
    aliases = load_aliases()
    threshold = float(cfg["dedup"]["role_similarity"])
    jobs = load_jobs()
    sent = [h for h in hand_rows if h["status"] in SENT_STATUSES | CSV_SENT]
    from .store import read_csv

    for r in read_csv()[1]:
        if (r.get("status") or "").strip().lower() in CSV_SENT:
            sent.append(
                {
                    "company": r.get("company", ""),
                    "role": r.get("role", ""),
                    "status": r.get("status"),
                    "date": parse_date(r.get("date")),
                    "id": None,
                }
            )
    for p, d in jobs:
        if effective_status(d) in SENT_STATUSES:
            sent.append(
                {
                    "company": d.get("company", ""),
                    "role": d.get("role", ""),
                    "status": effective_status(d),
                    "date": parse_date(d.get("applied_on")),
                    "id": p.parent.name,
                }
            )

    changes: list[str] = []
    for p, d in jobs:
        jid = p.parent.name
        status = effective_status(d)
        new = None
        if status == "drafted":
            mark = marks.get(jid, "")
            sheet_status = LABEL_TO_STATUS.get(statuses.get(jid, ""))
            if mark in MARK_APPLIED:
                new = "applied"
            elif mark in MARK_SKIP:
                new = "skipped"
            elif sheet_status and sheet_status != "drafted":
                new = sheet_status
            else:
                for s in sent:
                    if s.get("id") == jid:
                        continue
                    same_job = same_company(s["company"], d.get("company", ""), aliases) and similar_role(
                        s["role"], d.get("role", ""), threshold
                    )
                    if same_job:
                        new = "duplicate"
                        d["duplicate_of"] = f"{s['company']} / {s['role']} ({s['status']}, {s['date']})"
                        break
        else:
            sheet_status = LABEL_TO_STATUS.get(statuses.get(jid, ""))
            # The cell only counts as the user's edit if it differs from what the last sync wrote there;
            # otherwise a change made since (in the dashboard or with `mark`) would be undone.
            written = d.get("sheet_status")
            edited = sheet_status != written if written else sheet_status != status
            if sheet_status and edited and sheet_status not in (status, "drafted"):
                new = sheet_status
        if not new or new == status:
            continue
        changes.append(f"{d.get('company')} / {d.get('role')}: {status} -> {new}")
        if dry_run:
            continue
        d["status"] = new
        if new in SENT_STATUSES and not d.get("applied_on"):
            d["applied_on"] = today
        save_job(p, d)
        if status == "drafted" and new in TO_CSV:
            note = (
                f"duplicate of {d['duplicate_of']}"
                if new == "duplicate"
                else f"marked {new} in the tracker {today}"
            )
            set_csv_status(d.get("company", ""), d.get("role", ""), TO_CSV[new], note)
    return {"changes": changes, "hand_rows": hand_rows}


# ------------------------------------------------------------------ writing the workbook


@dataclass(frozen=True)
class Style:
    head_fill: PatternFill = field(default_factory=lambda: PatternFill("solid", fgColor="001F2A44"))
    head_font: Font = field(default_factory=lambda: Font(bold=True, color="00FFFFFF"))
    link_font: Font = field(default_factory=lambda: Font(color="001155CC", underline="single"))
    body_font: Font = field(default_factory=Font)
    wrap: Alignment = field(default_factory=lambda: Alignment(wrap_text=True, vertical="top"))
    center: Alignment = field(default_factory=lambda: Alignment(horizontal="center", vertical="top"))
    mark_fill: PatternFill = field(default_factory=lambda: PatternFill("solid", fgColor="00FFF2CC"))


def put(
    ws: Worksheet, row: int, col: int, value: CellData, link: str | None = None, st: Style | None = None
) -> Cell:
    """Write a value as plain data. Text that starts with = + - @ is stored as text, never as a formula."""
    st = st or Style()
    cell = ws.cell(row=row, column=col)
    if not isinstance(cell, Cell):
        raise ValueError(
            f"row {row}, column {col} of {ws.title} is part of a merged cell; unmerge it in the spreadsheet"
        )
    cell.value = value
    if isinstance(value, str) and cell.data_type == "f":
        cell.data_type = "s"
    cell.alignment = st.wrap
    if link:
        cell.hyperlink = link
        cell.font = st.link_font
    else:
        cell.hyperlink = None
        cell.font = st.body_font
    return cell


def _ensure_headers(ws: Worksheet, headers: list[str], widths: dict[str, int], st: Style) -> dict[str, int]:
    """Make sure every header exists (appending missing ones at the right); return name -> column."""
    h = _header_map(ws)
    for name in headers:
        if name not in h:
            col = (max(h.values()) + 1) if h else 1
            h[name] = col
            c = ws.cell(row=1, column=col, value=name)
            c.fill, c.font = st.head_fill, st.head_font
            ws.column_dimensions[get_column_letter(col)].width = widths.get(name, 14)
    return h


WIDTHS = {
    "ID": 10,
    "Date": 11,
    "Added": 11,
    "Company": 22,
    "Role": 32,
    "Score": 7,
    "Status": 12,
    "Applied on": 11,
    "Apply via": 16,
    "Posting": 9,
    "Open": 8,
    "CV": 8,
    "Cover letter": 10,
    "Form answers": 10,
    "Contacts": 40,
    "Cold messages": 10,
    "Cold message": 10,
    "Notes": 40,
    "Pay": 14,
    "What to do": 50,
    "Mark": 10,
    "#": 5,
}


def new_workbook() -> Workbook:
    st = Style()
    wb = openpyxl.Workbook()
    ws = wb.worksheets[0]
    ws.title = TODO
    _ensure_headers(ws, TODO_HEADERS, WIDTHS, st)
    apps = wb.create_sheet(APPS)
    _ensure_headers(apps, APPS_HEADERS, WIDTHS, st)
    dv = DataValidation(
        type="list",
        formula1='"'
        + ",".join(
            STATUS_LABELS[s]
            for s in ("drafted", "applied", "interview", "offer", "rejected", "withdrawn", "skipped")
        )
        + '"',
        allow_blank=True,
    )
    apps.add_data_validation(dv)
    dv.add("F2:F100000")
    how = wb.create_sheet(HOWTO)
    lines = [
        "How this tracker works",
        "",
        "To Apply: jobs with a tailored CV and cover letter ready. Open the links, apply yourself, then pick",
        "  'Applied' in the Mark column (or 'Skip' if you won't apply). The next run (or the",
        "  'Update spreadsheet' button) moves it to Applications and removes it from this list.",
        "Applications: everything drafted or sent. Change Status when something happens",
        "  (Interview, Rejected...).",
        "  Rows you add by hand are kept and are used to avoid drafting the same job twice.",
        "Nothing here is ever sent anywhere. Close this file before the daily run so it can be updated;",
        "  if it is open, the run saves everything and updates the sheet next time.",
    ]
    for i, text in enumerate(lines, start=1):
        how.cell(row=i, column=1, value=text)
    how.column_dimensions["A"].width = 110
    for w in (ws, apps):
        w.freeze_panes = "C2" if w is ws else "D2"
        w.column_dimensions["A"].hidden = w is apps  # Applications: hide ID
    return wb


def _save(wb: Workbook, path: Path, keep: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tracker.", suffix=".xlsx", dir=path.parent)
    os.close(fd)
    try:
        wb.save(tmp)
        backup(path, keep)
        try:
            os.replace(tmp, path)
        except PermissionError as exc:
            raise TrackerLockedError(str(path)) from exc
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def init_workbook(path: Path, keep: int) -> bool:
    if path.exists():
        return False
    _save(new_workbook(), path, keep)
    return True


def _waiting() -> list[tuple[Path, dict[str, Any]]]:
    rows = [(p, d) for p, d in load_jobs() if effective_status(d) == "drafted"]
    rows.sort(key=lambda t: (-(t[1].get("score") or 0), t[1].get("drafted") or ""))
    return rows


def sync_excel(path: Path, cfg: dict[str, Any], dry_run: bool = False) -> dict[str, Any]:
    keep = int(cfg["tracker"]["backups_to_keep"])
    created = False
    if not path.exists():
        if dry_run:
            return {
                "created": False,
                "would_create": str(path),
                "changes": [],
                "to_apply": len(_waiting()),
            }
        init_workbook(path, keep)
        created = True
    try:
        wb = openpyxl.load_workbook(path)
    except PermissionError as exc:
        raise TrackerLockedError(str(path)) from exc
    marks, statuses, hand_rows = read_marks(wb)
    result = apply_marks(marks, statuses, hand_rows, cfg, dry_run)
    if dry_run:
        return {
            "created": False,
            "changes": result["changes"],
            "to_apply": len(_waiting()),
            "dry_run": True,
        }

    st = Style()
    if APPS not in wb.sheetnames:
        wb.create_sheet(APPS)
    apps = wb[APPS]
    ah = _ensure_headers(apps, APPS_HEADERS, WIDTHS, st)
    by_id: dict[str, int] = {}
    for r in range(2, apps.max_row + 1):
        v = apps.cell(r, ah["ID"]).value
        if v:
            by_id[str(v)] = r
    added = updated = 0
    for p, d in load_jobs():
        jid = p.parent.name
        status = effective_status(d)
        existing = by_id.get(jid)
        if existing is None:
            r = apps.max_row + 1
            added += 1
        else:
            r = existing
            updated += 1
        put(apps, r, ah["ID"], jid, st=st)
        put(apps, r, ah["Date"], d.get("drafted"), st=st)
        put(apps, r, ah["Company"], d.get("company"), st=st)
        put(apps, r, ah["Role"], d.get("role"), st=st)
        put(apps, r, ah["Score"], d.get("score"), st=st)
        put(apps, r, ah["Status"], STATUS_LABELS.get(status, status.title()), st=st)
        if d.get("sheet_status") != status:
            d["sheet_status"] = status
            save_job(p, d)
        put(apps, r, ah["Applied on"], d.get("applied_on"), st=st)
        put(apps, r, ah["Apply via"], d.get("apply_via"), st=st)
        link = d.get("apply_url") or d.get("posting_url")
        put(apps, r, ah["Posting"], "Open" if link else None, link=link, st=st)
        put(apps, r, ah["CV"], "CV" if _uri(d.get("cv_pdf")) else None, link=_uri(d.get("cv_pdf")), st=st)
        put(
            apps,
            r,
            ah["Cover letter"],
            "Letter" if _uri(d.get("cover_pdf")) else None,
            link=_uri(d.get("cover_pdf")),
            st=st,
        )
        put(
            apps,
            r,
            ah["Form answers"],
            "Answers" if _uri(d.get("answers_file")) else None,
            link=_uri(d.get("answers_file")),
            st=st,
        )
        put(apps, r, ah["Contacts"], contact_text(d) or None, st=st)
        put(
            apps,
            r,
            ah["Cold messages"],
            "Drafts" if _uri(d.get("outreach_file")) else None,
            link=_uri(d.get("outreach_file")),
            st=st,
        )
        note = []
        if d.get("pay"):
            note.append(f"pay {d['pay']}")
        if d.get("duplicate_of"):
            note.append(f"duplicate of {d['duplicate_of']}")
        if d.get("gaps"):
            note.append("prepare for: " + ", ".join(d["gaps"]))
        put(apps, r, ah["Notes"], " · ".join(note) or None, st=st)
        by_id[jid] = r
    apps.auto_filter.ref = f"A1:{get_column_letter(max(ah.values()))}{apps.max_row}"

    # Rebuild To Apply
    if TODO in wb.sheetnames:
        idx = wb.sheetnames.index(TODO)
        del wb[TODO]
    else:
        idx = 0
    ws = wb.create_sheet(TODO, idx)
    th = _ensure_headers(ws, TODO_HEADERS, WIDTHS, st)
    ws.freeze_panes = "C2"
    ws.column_dimensions[get_column_letter(th["ID"])].hidden = True
    waiting = _waiting()
    if waiting:
        dv = DataValidation(type="list", formula1='"Applied,Skip"', allow_blank=True)
        ws.add_data_validation(dv)
        col = get_column_letter(th["Mark"])
        dv.add(f"{col}2:{col}{len(waiting) + 1}")
    from .store import company_heads_up

    for n, (p, d) in enumerate(waiting, start=1):
        r = n + 1
        heads = company_heads_up(p.parent.name, d.get("company", ""), hand_rows)
        put(ws, r, th["#"], n, st=st)
        put(ws, r, th["Added"], d.get("drafted"), st=st)
        put(ws, r, th["Company"], d.get("company"), st=st)
        put(ws, r, th["Role"], d.get("role"), st=st)
        put(ws, r, th["Score"], d.get("score"), st=st)
        put(ws, r, th["Pay"], d.get("pay") or "not stated", st=st)
        put(
            ws,
            r,
            th["Apply via"],
            (d.get("apply_via") or "") + (" (account needed)" if d.get("needs_account") else ""),
            st=st,
        )
        put(ws, r, th["What to do"], what_to_do(d, heads), st=st)
        link = d.get("apply_url") or d.get("posting_url")
        put(ws, r, th["Open"], "Open" if link else None, link=link, st=st)
        put(ws, r, th["CV"], "CV" if _uri(d.get("cv_pdf")) else "—", link=_uri(d.get("cv_pdf")), st=st)
        put(
            ws,
            r,
            th["Cover letter"],
            "Letter" if _uri(d.get("cover_pdf")) else "—",
            link=_uri(d.get("cover_pdf")),
            st=st,
        )
        put(
            ws,
            r,
            th["Form answers"],
            "Answers" if _uri(d.get("answers_file")) else "—",
            link=_uri(d.get("answers_file")),
            st=st,
        )
        put(ws, r, th["Contacts"], contact_text(d) or "not found", st=st)
        put(
            ws,
            r,
            th["Cold message"],
            "Drafts" if _uri(d.get("outreach_file")) else "—",
            link=_uri(d.get("outreach_file")),
            st=st,
        )
        c = put(ws, r, th["Mark"], None, st=st)
        c.fill, c.alignment = st.mark_fill, st.center
        put(ws, r, th["ID"], p.parent.name, st=st)
    if not waiting:
        ws.cell(row=2, column=th["Company"], value="Nothing waiting. The next daily run adds new jobs here.")
    ws.auto_filter.ref = f"A1:{get_column_letter(max(th.values()))}{max(2, len(waiting) + 1)}"

    _save(wb, path, keep)
    return {
        "created": created,
        "added": added,
        "updated": updated,
        "changes": result["changes"],
        "to_apply": len(waiting),
        "path": str(path),
    }


def sync_csv(path: Path, cfg: dict[str, Any], dry_run: bool = False) -> dict[str, Any]:
    """CSV backend: marks come from `pipeline.py mark`; this writes one CSV view of every job."""
    result = apply_marks({}, {}, [], cfg, dry_run)
    if dry_run:
        return {"changes": result["changes"], "to_apply": len(_waiting()), "dry_run": True}
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(
        [
            "ID",
            "Drafted",
            "Company",
            "Role",
            "Score",
            "Status",
            "Applied on",
            "Apply via",
            "Link",
            "CV",
            "Cover letter",
            "Contacts",
            "What to do",
        ]
    )
    for p, d in load_jobs():
        status = effective_status(d)
        cells = [
            p.parent.name,
            d.get("drafted"),
            d.get("company"),
            d.get("role"),
            d.get("score"),
            STATUS_LABELS.get(status, status),
            d.get("applied_on"),
            d.get("apply_via"),
            d.get("apply_url") or d.get("posting_url"),
            d.get("cv_pdf"),
            d.get("cover_pdf"),
            contact_text(d).replace("\n", " | "),
            what_to_do(d, None) if status == "drafted" else "",
        ]
        w.writerow([("'" + c) if isinstance(c, str) and c[:1] in "=+-@" else c for c in cells])
    backup(path, int(cfg["tracker"]["backups_to_keep"]))
    atomic_write_text(path, buf.getvalue(), newline="")
    return {"changes": result["changes"], "to_apply": len(_waiting()), "path": str(path)}
