"""Pages and actions."""

from __future__ import annotations

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from jobkit import store
from jobkit.io_util import LockedError

from app import data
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
    return None, "ok"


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


@router.get("/", response_class=HTMLResponse)
async def overview(request: Request) -> HTMLResponse:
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


@router.get("/to-apply", response_class=HTMLResponse)
async def to_apply(request: Request) -> HTMLResponse:
    jobs = data.load_jobs()
    return page(
        request,
        "to_apply.html",
        "To Apply",
        "to-apply",
        jobs=jobs.by_status("drafted"),
        problems=jobs.problems,
    )


@router.post("/jobs/{job_id}/mark")
async def mark(
    job_id: str,
    status: Annotated[Literal["applied", "skipped"], Form()],
    back: Annotated[Literal["to-apply", "job"], Form()] = "to-apply",
) -> RedirectResponse:
    try:
        result = store.mark_job(job_id, status)
    except store.MarkError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except LockedError:
        log.warning("mark refused: records locked", extra={"job": job_id})
        return RedirectResponse("/to-apply?notice=busy", status_code=303)
    log.info("job marked", extra=result)
    target = f"/jobs/{job_id}" if back == "job" else "/to-apply"
    return RedirectResponse(f"{target}?notice=marked&job={job_id}&to={result['to']}", status_code=303)


StatusChoice = Literal["applied", "interview", "offer", "rejected", "withdrawn", "skipped"]


@router.get("/applications", response_class=HTMLResponse)
async def applications(request: Request) -> HTMLResponse:
    jobs = data.load_jobs()
    order = {"interview": 0, "offer": 0, "applied": 1, "drafted": 2}
    listed = sorted(jobs.jobs, key=lambda j: (order.get(j.status, 3), -(j.score or 0)))
    return page(
        request,
        "applications.html",
        "Applications",
        "applications",
        jobs=listed,
        problems=jobs.problems,
        choices=data.EDITABLE_STATUSES,
        labels=data.STATUS_LABELS,
    )


@router.post("/jobs/{job_id}/status")
async def change_status(job_id: str, status: Annotated[StatusChoice, Form()]) -> RedirectResponse:
    try:
        result = store.mark_job(job_id, status)
    except store.MarkError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except LockedError:
        log.warning("status change refused: records locked", extra={"job": job_id})
        return RedirectResponse("/applications?notice=busy", status_code=303)
    log.info("job status changed", extra=result)
    return RedirectResponse(f"/applications?notice=marked&job={job_id}&to={result['to']}", status_code=303)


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
