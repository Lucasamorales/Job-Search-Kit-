"""Pages and actions."""

from __future__ import annotations

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from jobkit import config as cfgmod
from jobkit import store, tracker
from jobkit.io_util import LockedError, run_lock

from app import data, listing
from app.answers import parse_answers, parse_outreach
from app.server import render

log = logging.getLogger("app.routes")
router = APIRouter()


def notice(request: Request) -> tuple[str | None, str]:
    """Turn the ?notice=... left by an action's redirect into a message (built here, never echoed)."""
    params = request.query_params
    kind = params.get("notice")
    if kind == "marked":
        job = data.get_job(params.get("job", ""))
        label = data.STATUS_LABELS.get(params.get("to", ""), "")
        if job and label:
            return f"{job.company} · {job.role} marked {label}.", "ok"
    if kind == "busy":
        return "Another step is updating your records right now. Try again in a minute.", "warn"
    if kind == "synced":
        changes = params.get("changes", "")
        count = int(changes) if changes.isdigit() else 0
        picked = f" and picked up {count} change(s) you made in it" if count else ""
        return f"Spreadsheet updated{picked}.", "ok"
    if kind == "tracker-open":
        return (
            "The spreadsheet is open in another program. Close it and press Update spreadsheet again.",
            "warn",
        )
    if kind == "settings-problem":
        return "The settings have a problem, so the spreadsheet was not updated. See Settings.", "bad"
    return None, "ok"


# Pages that only show the user's jobs and runs: before setup they are empty, so they send the user to
# Set up, where the wizard explains why (?first=<page>).
SETUP_FIRST = ("overview", "to-apply", "applications", "runs")


def setup_first(request: Request, page_key: str) -> RedirectResponse | None:
    if data.profile_ready() or request.app.state.settings.demo:
        return None
    return RedirectResponse(f"/setup?first={page_key}", status_code=303)


TO_APPLY_SORTS = ("score", "newest", "company")
APPLICATION_SORTS = ("status", "score", "newest", "company")
LIST_STATUSES = ("drafted", "applied", "interview", "offer", "rejected", "withdrawn", "skipped", "duplicate")


def _back_to(base: str, list_state: str, sorts: tuple[str, ...], extra: str) -> str:
    """Where an action returns to: the same list, filters and page (rebuilt, never echoed as sent)."""
    query = listing.parse_string(list_state, sorts, LIST_STATUSES)
    params = "&".join(p for p in (query.params(default_sort=sorts[0]), extra) if p)
    return f"{base}?{params}" if params else base


def page(request: Request, name: str, title: str, active: str, **context: object) -> HTMLResponse:
    flash, flash_kind = notice(request)
    return render(
        request,
        name,
        {
            "title": title,
            "active": active,
            "flash": flash,
            "flash_kind": flash_kind,
            "file_href": data.file_href,
            **context,
        },
    )


@router.get("/", response_class=HTMLResponse, response_model=None)
async def overview(request: Request) -> HTMLResponse | RedirectResponse:
    redirect = setup_first(request, "overview")
    if redirect:
        return redirect
    jobs = data.load_jobs()
    counts = data.status_counts(jobs.jobs)
    return page(
        request,
        "overview.html",
        "Overview",
        "overview",
        counts=counts,
        total=len(jobs.jobs),
        runs=data.recent_runs(5),
        problems=data.setup_problems() + jobs.problems,
        top=jobs.by_status("drafted")[:3],
    )


@router.get("/to-apply", response_class=HTMLResponse, response_model=None)
async def to_apply(request: Request) -> HTMLResponse | RedirectResponse:
    redirect = setup_first(request, "to-apply")
    if redirect:
        return redirect
    jobs = data.load_jobs()
    query = listing.parse(request.query_params, TO_APPLY_SORTS)
    result = listing.select(jobs.by_status("drafted"), query)
    return page(
        request,
        "to_apply.html",
        "To Apply",
        "to-apply",
        jobs=result.items,
        result=result,
        sorts=TO_APPLY_SORTS,
        sort_labels=listing.SORT_LABELS,
        score_choices=listing.SCORE_CHOICES,
        list_state=result.query.params(),
        problems=jobs.problems,
    )


@router.post("/jobs/{job_id}/mark")
async def mark(
    job_id: str,
    status: Annotated[Literal["applied", "skipped"], Form()],
    back: Annotated[Literal["to-apply", "job"], Form()] = "to-apply",
    list_state: Annotated[str, Form(alias="list")] = "",
) -> RedirectResponse:
    try:
        result = store.mark_job(job_id, status)
    except store.MarkError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except LockedError:
        log.warning("mark refused: records locked", extra={"job": job_id})
        return RedirectResponse(
            _back_to("/to-apply", list_state, TO_APPLY_SORTS, "notice=busy"), status_code=303
        )
    log.info("job marked", extra=result)
    done = f"notice=marked&job={job_id}&to={result['to']}"
    if back == "job":
        return RedirectResponse(f"/jobs/{job_id}?{done}", status_code=303)
    return RedirectResponse(_back_to("/to-apply", list_state, TO_APPLY_SORTS, done), status_code=303)


StatusChoice = Literal["applied", "interview", "offer", "rejected", "withdrawn", "skipped"]


@router.get("/applications", response_class=HTMLResponse, response_model=None)
async def applications(request: Request) -> HTMLResponse | RedirectResponse:
    redirect = setup_first(request, "applications")
    if redirect:
        return redirect
    jobs = data.load_jobs()
    query = listing.parse(request.query_params, APPLICATION_SORTS, LIST_STATUSES)
    result = listing.select(jobs.jobs, query)
    return page(
        request,
        "applications.html",
        "Applications",
        "applications",
        jobs=result.items,
        result=result,
        sorts=APPLICATION_SORTS,
        sort_labels=listing.SORT_LABELS,
        score_choices=listing.SCORE_CHOICES,
        statuses=LIST_STATUSES,
        list_state=result.query.params(default_sort="status"),
        problems=jobs.problems,
        choices=data.EDITABLE_STATUSES,
        labels=data.STATUS_LABELS,
    )


@router.post("/jobs/{job_id}/status")
async def change_status(
    job_id: str,
    status: Annotated[StatusChoice, Form()],
    list_state: Annotated[str, Form(alias="list")] = "",
) -> RedirectResponse:
    try:
        result = store.mark_job(job_id, status)
    except store.MarkError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except LockedError:
        log.warning("status change refused: records locked", extra={"job": job_id})
        return RedirectResponse(
            _back_to("/applications", list_state, APPLICATION_SORTS, "notice=busy"), status_code=303
        )
    log.info("job status changed", extra=result)
    done = f"notice=marked&job={job_id}&to={result['to']}"
    return RedirectResponse(_back_to("/applications", list_state, APPLICATION_SORTS, done), status_code=303)


@router.get("/jobs/{job_id}", response_class=HTMLResponse)
async def job_detail(request: Request, job_id: str) -> HTMLResponse:
    job = data.get_job(job_id)
    if job is None:
        raise HTTPException(
            status_code=404, detail="That application does not exist (it may have been removed)."
        )
    return page(
        request,
        "job.html",
        f"{job.company} · {job.role}",
        "to-apply" if job.status == "drafted" else "applications",
        job=job,
        outreach=data.outreach_text(job),
        drafts=parse_outreach(data.outreach_text(job) or "")[1],
    )


@router.get("/jobs/{job_id}/answers", response_class=HTMLResponse)
async def job_answers(request: Request, job_id: str) -> HTMLResponse:
    """The job's form answers and message drafts as cards with Copy buttons."""
    job = data.get_job(job_id)
    if job is None:
        raise HTTPException(
            status_code=404, detail="That application does not exist (it may have been removed)."
        )
    answers_text = data.read_text_file(job.answers_file)
    outreach = data.outreach_text(job)
    return page(
        request,
        "answers.html",
        f"{job.company} · Form answers",
        "to-apply" if job.status == "drafted" else "applications",
        job=job,
        answers=parse_answers(answers_text) if answers_text else None,
        drafts=parse_outreach(outreach)[1] if outreach else [],
    )


@router.get("/files/{relative:path}")
async def serve_file(relative: str) -> FileResponse:
    path = data.resolve_file(relative)
    if path is None:
        log.warning("file refused", extra={"requested": relative})
        raise HTTPException(status_code=404, detail="That file is not available.")
    media = data.ALLOWED_FILE_TYPES[path.suffix.lower()]
    if media.startswith("text/"):
        media += "; charset=utf-8"
    return FileResponse(
        path,
        media_type=media,
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post("/sync")
async def sync_tracker() -> RedirectResponse:
    try:
        cfg = cfgmod.load()
        path = cfgmod.tracker_path(cfg)
        with run_lock("dashboard sync"):
            if cfg["tracker"]["backend"] == "excel":
                result = tracker.sync_excel(path, cfg)
            else:
                result = tracker.sync_csv(path, cfg)
    except cfgmod.ConfigError as exc:
        log.warning("sync refused: settings problem", extra={"error": str(exc)})
        return RedirectResponse("/?notice=settings-problem", status_code=303)
    except tracker.TrackerLockedError:
        log.warning("sync refused: spreadsheet open")
        return RedirectResponse("/?notice=tracker-open", status_code=303)
    except LockedError:
        log.warning("sync refused: records locked")
        return RedirectResponse("/?notice=busy", status_code=303)
    changes = len(result.get("changes", []))
    log.info("spreadsheet synced", extra={"changes": changes, "to_apply": result.get("to_apply")})
    return RedirectResponse(f"/?notice=synced&changes={changes}", status_code=303)


@router.post("/quit", response_class=HTMLResponse)
async def quit_app(request: Request) -> HTMLResponse:
    """Stop the dashboard: started from its icon it has no window to close."""
    server = getattr(request.app.state, "server", None)
    if server is not None:
        server.should_exit = True
    log.info("dashboard closing", extra={"stopping": server is not None})
    return page(request, "closed.html", "Closed", "")


@router.get("/runs", response_class=HTMLResponse, response_model=None)
async def runs(request: Request) -> HTMLResponse | RedirectResponse:
    redirect = setup_first(request, "runs")
    if redirect:
        return redirect
    return page(request, "runs.html", "Runs", "runs", runs=data.recent_runs(30), has_log=data.run_log)


@router.get("/runs/{run_id}", response_class=HTMLResponse)
async def run_detail(request: Request, run_id: str) -> HTMLResponse:
    text = data.run_log(run_id)
    if text is None:
        raise HTTPException(status_code=404, detail="There is no log for that run.")
    return page(request, "run_log.html", f"Run {run_id}", "runs", run_id=run_id, log_text=text)
