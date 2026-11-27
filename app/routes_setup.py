"""The setup page, the editable settings page, and the state endpoint the guided tour can read."""

from __future__ import annotations

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from jobkit import config as cfgmod
from jobkit import tracker

from app import actions, activity, config_form, notices, setup_flow, sites, updates
from app.routes import page
from app.settings import AppSettings
from app.system import System
from app.tasks import LABELS, BusyError, Finisher, Kind, TaskManager, log_tail, log_text

log = logging.getLogger("app.routes_setup")
router = APIRouter()

NOTICES: dict[str, tuple[str, str]] = {
    "cv-saved": ("Got your CV.", "ok"),
    "started": ("Started. This page updates by itself while it runs.", "ok"),
    "busy": ("Something else is still running. Wait for it to finish, then try again.", "warn"),
    "demo": ("This is the demo, so buttons that start programs are turned off.", "warn"),
    "untrusted": ("Connect your Claude account first (step 1).", "warn"),
    "no-claude": ("Claude Code isn't installed yet. Double-click Install.bat in the kit folder.", "bad"),
    "no-cv": ("Add your CV first.", "warn"),
    "no-settings": ("Save your search settings first.", "warn"),
    "claude-opened": (
        "A Claude window opened. Sign in there, answer Yes to 'trust this folder', "
        "then close it and come back.",
        "ok",
    ),
    "skipped": ("Skipped. You can answer them later from this page.", "ok"),
    "settings-saved": ("Settings saved.", "ok"),
    "mode-draft": ("From now on the daily search writes CVs and cover letters.", "ok"),
}


# Shown when another page sent a new user here (?first=...); the wizard says it too.
FIRST_LABELS = {
    "overview": "The Overview",
    "to-apply": "To Apply",
    "applications": "Applications",
    "runs": "Runs",
}


def _settings(request: Request) -> AppSettings:
    settings: AppSettings = request.app.state.settings
    return settings


def _system(request: Request) -> System:
    system: System = request.app.state.system
    return system


def _tasks(request: Request) -> TaskManager:
    tasks: TaskManager = request.app.state.tasks
    return tasks


def _flow(request: Request) -> setup_flow.Flow:
    settings = _settings(request)
    return setup_flow.build(_system(request), _tasks(request), settings.root, settings.demo)


def _back(code: str, anchor: str = "") -> RedirectResponse:
    return RedirectResponse(f"/setup?notice={code}{'#' + anchor if anchor else ''}", status_code=303)


def _setup_notice(request: Request) -> tuple[str | None, str]:
    found = NOTICES.get(request.query_params.get("notice", ""))
    return found if found else (None, "ok")


@router.get("/setup", response_class=HTMLResponse)
async def setup_page(request: Request) -> HTMLResponse:
    flow = _flow(request)
    flash, kind = _setup_notice(request)
    return page(
        request,
        "setup.html",
        "Set up",
        "setup",
        flow=flow,
        setup_flash=flash,
        setup_flash_kind=kind,
        logs={k: log_tail(k) for k in LABELS},
        working=working_now(_tasks(request)),
        first_page=FIRST_LABELS.get(request.query_params.get("first", "")),
    )


def _guard(request: Request, needs_trust: bool = True) -> RedirectResponse | None:
    """Refuse a step that would start a program when it can't or shouldn't."""
    if _settings(request).demo:
        return _back("demo")
    system = _system(request)
    if system.claude_path() is None:
        return _back("no-claude")
    if needs_trust and not system.folder_trusted(_settings(request).root):
        # Untrusted, Claude Code ignores the kit's permission list, including the email read-only rule.
        return _back("untrusted", "step-claude")
    return None


@router.post("/setup/claude")
async def open_claude(request: Request) -> Response:
    refused = _guard(request, needs_trust=False)
    if refused:
        return refused
    _system(request).open_window(actions.start_claude_window_argv(), _settings(request).root)
    log.info("claude window opened")
    return _back("claude-opened", "step-claude")


@router.post("/setup/cv")
async def upload_cv(request: Request, cv: Annotated[UploadFile, File()]) -> Response:
    if _settings(request).demo:
        return _back("demo")
    data = await cv.read(actions.CV_MAX_BYTES + 1)
    try:
        actions.save_cv(data)
    except actions.ActionError as exc:
        flow = _flow(request)
        return page(
            request,
            "setup.html",
            "Set up",
            "setup",
            flow=flow,
            setup_flash=str(exc),
            setup_flash_kind="bad",
            logs={k: log_tail(k) for k in LABELS},
            working=working_now(_tasks(request)),
        )
    return _back("cv-saved", "step-profile")


def _start(
    request: Request,
    kind: Kind,
    argv: list[str],
    timeout_s: float,
    finish: Finisher | None = None,
    anchor: str = "",
) -> RedirectResponse:
    tasks = _tasks(request)
    try:
        if finish is None:
            tasks.start(kind, argv, _settings(request).root, timeout_s)
        else:
            tasks.start(kind, argv, _settings(request).root, timeout_s, finish)
    except BusyError:
        return _back("busy", anchor)
    return _back("started", anchor)


@router.post("/setup/profile")
async def build_profile(request: Request) -> Response:
    refused = _guard(request)
    if refused:
        return refused
    if not actions.cv_files():
        return _back("no-cv", "step-cv")
    claude = _system(request).claude_path() or ""
    actions.start_fresh_profile()
    return _start(
        request,
        "profile-build",
        actions.claude_argv(claude, "/app-profile build"),
        actions.PROFILE_TIMEOUT_S,
        actions.finish_profile("build"),
        "step-profile",
    )


@router.post("/setup/answers")
async def answers(request: Request, action: Annotated[Literal["finish", "skip"], Form()]) -> Response:
    if action == "skip":
        actions.save_answers({})
        return _back("skipped", "step-settings")
    refused = _guard(request)
    if refused:
        return refused
    form = await request.form()
    actions.save_answers({k: v for k, v in form.items() if isinstance(v, str)})
    claude = _system(request).claude_path() or ""
    actions.clear_profile_result()
    return _start(
        request,
        "profile-finish",
        actions.claude_argv(claude, "/app-profile finish"),
        actions.PROFILE_TIMEOUT_S,
        actions.finish_profile("finish"),
        "step-questions",
    )


@router.post("/setup/check")
async def check(request: Request) -> Response:
    refused = _guard(request, needs_trust=False)
    if refused:
        return refused
    return _start(
        request, "check", actions.check_argv(), actions.CHECK_TIMEOUT_S, actions.finish_check, "step-check"
    )


@router.post("/setup/test-search")
async def test_search(request: Request) -> Response:
    refused = _guard(request)
    if refused:
        return refused
    if setup_flow.settings_state()[0] is None:
        return _back("no-settings", "step-settings")
    return _start(
        request,
        "test-search",
        actions.test_search_argv(),
        actions.test_search_timeout_s(),
        actions.finish_test_search,
        "step-test",
    )


@router.post("/setup/start")
async def start_daily(request: Request) -> Response:
    refused = _guard(request)
    if refused:
        return refused
    if setup_flow.settings_state()[0] is None:
        return _back("no-settings", "step-settings")
    problems = config_form.save({("run", "mode"): "draft"})
    if problems:
        return _back("no-settings", "step-settings")
    return _start(
        request,
        "schedule",
        actions.schedule_argv(remove=False),
        actions.SCHEDULE_TIMEOUT_S,
        anchor="step-daily",
    )


@router.post("/setup/pause")
async def pause_daily(request: Request) -> Response:
    refused = _guard(request, needs_trust=False)
    if refused:
        return refused
    return _start(
        request,
        "unschedule",
        actions.schedule_argv(remove=True),
        actions.SCHEDULE_TIMEOUT_S,
        anchor="step-daily",
    )


def working_now(tasks: TaskManager) -> dict[str, object]:
    """The running step, its live activity and how long it usually takes (None fields when idle)."""
    busy = tasks.current()
    if busy is None:
        return {"busy": None}
    now = activity.parse(log_text(busy.kind))
    return {
        "busy": busy.kind,
        "label": busy.label,
        "started": busy.started,
        "typical": activity.TYPICAL.get(busy.kind, ""),
        "actions": now.actions,
        "latest": now.latest,
    }


@router.get("/api/notices")
async def notices_now(request: Request) -> JSONResponse:
    """Notifications for every page: finished steps and runs, and a new version when there is one."""
    settings = _settings(request)
    if not settings.demo:
        updates.refresh_in_background(settings.root, _system(request))
    return JSONResponse(notices.collect(_tasks(request), settings.root))


@router.get("/api/activity")
async def activity_now(request: Request) -> JSONResponse:
    """What the running step is doing, for the Set up page's progress line."""
    return JSONResponse(working_now(_tasks(request)))


@router.get("/api/state")
async def state(request: Request) -> JSONResponse:
    """The setup state for the guided tour (and anything else on the page that wants it)."""
    return JSONResponse(_flow(request).as_json())


# --- Settings ---


def _settings_page(
    request: Request,
    values: dict[str, str],
    errors: dict[str, str],
    problems: list[str],
    status_code: int = 200,
) -> HTMLResponse:
    flash, kind = _setup_notice(request)
    cfg = setup_flow.settings_state()[0]
    response = page(
        request,
        "settings.html",
        "Settings",
        "settings",
        groups=config_form.GROUPS,
        values=values,
        errors=errors,
        problems=problems,
        sites=sites.list_sites(),
        settings_flash=flash,
        settings_flash_kind=kind,
        mode=cfg["run"]["mode"] if cfg else None,
    )
    response.status_code = status_code
    return response


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request) -> HTMLResponse:
    try:
        cfg = config_form.current()
        values = config_form.form_values(cfg)
        # The form still shows a broken file, so the fix can be made here and saved.
        problems = cfgmod.validate(cfg)
    except cfgmod.ConfigError as exc:
        values = config_form.form_values(cfgmod.defaults())
        problems = [str(exc)]
    return _settings_page(request, values, {}, problems)


def _make_spreadsheet() -> None:
    """Create the Excel tracker if it doesn't exist yet, so the first run has somewhere to write."""
    cfg = cfgmod.load()
    if cfg["tracker"]["backend"] != "excel":
        return
    try:
        tracker.init_workbook(cfgmod.tracker_path(cfg), int(cfg["tracker"]["backups_to_keep"]))
    except (tracker.TrackerLockedError, OSError) as exc:
        # The daily run creates it too, so this is only a head start.
        log.warning("spreadsheet not created", extra={"error": str(exc)})


@router.post("/settings")
async def save_settings(request: Request) -> Response:
    form = await request.form()
    submitted = {k: v for k, v in form.items() if isinstance(v, str)}
    parsed = config_form.parse(submitted)
    if parsed.errors:
        return _settings_page(request, submitted, parsed.errors, [], 400)
    problems = config_form.save(parsed.changes)
    if problems:
        return _settings_page(request, submitted, {}, problems, 400)
    actions.confirm_settings()
    if not _settings(request).demo:
        sites.set_enabled({str(v) for v in form.getlist("site")})
        _make_spreadsheet()
    return RedirectResponse("/settings?notice=settings-saved", status_code=303)
