"""Pages and actions."""

from __future__ import annotations

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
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
