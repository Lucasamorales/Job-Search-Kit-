"""HTTP layer: middleware (request IDs, local-only host, same-origin writes), error handling, routes."""

from __future__ import annotations

import logging
import os
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.logs import request_id
from app.settings import AppSettings
from app.system import RealSystem, System
from app.tasks import TaskManager

log = logging.getLogger("app")

HERE = Path(__file__).resolve().parent
LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]", "::1"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

templates = Jinja2Templates(directory=str(HERE / "templates"))
templates.env.globals["nav_items"] = [
    ("setup", "Set up", "/setup"),
    ("overview", "Overview", "/"),
    ("to-apply", "To Apply", "/to-apply"),
    ("applications", "Applications", "/applications"),
    ("runs", "Runs", "/runs"),
    ("settings", "Settings", "/settings"),
]


def _rich(text: str) -> Markup:
    """Display text safely: escape it, then **bold** and http(s) links become markup."""
    out = str(escape(text))
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(
        r"(https?://[^\s<\"']+[^\s<\"'.,;:)])",
        r'<a href="\1" target="_blank" rel="noopener noreferrer">\1</a>',
        out,
    )
    return Markup(out)  # noqa: S704 - built from escaped text above


def _plain(text: str) -> str:
    """What Copy puts on the clipboard: the text without **bold** marks."""
    return re.sub(r"\*\*(.+?)\*\*", r"\1", text)


def _title_case(text: str) -> str:
    """Section titles arrive in capitals (GREENHOUSE FORM); show them like the page's other headings."""
    return text.capitalize() if text.isupper() else text


templates.env.filters["rich"] = _rich
templates.env.filters["plain"] = _plain
templates.env.filters["title_case"] = _title_case
# The guided tour is optional: base.html loads static/tour.js only once someone has written it.
templates.env.globals["tour_script"] = (HERE / "static" / "tour.js").is_file()

Handler = Callable[[Request], Awaitable[Response]]


def _hostname(host_header: str) -> str:
    return urlsplit(f"//{host_header}").hostname or ""


def _same_origin(request: Request) -> bool:
    """A write must come from a page this app served (blocks cross-site form posts)."""
    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    if origin is not None:
        return origin == f"http://{host}"
    referer = request.headers.get("referer")
    return referer is not None and referer.startswith(f"http://{host}/")


def render(request: Request, name: str, context: dict[str, object], status_code: int = 200) -> HTMLResponse:
    return templates.TemplateResponse(
        request, name, {**context, "request_id": request_id.get()}, status_code=status_code
    )


def create_app(settings: AppSettings, system: System | None = None) -> FastAPI:
    # jobkit resolves its folder from this variable on every call.
    os.environ["JOBKIT_ROOT"] = str(settings.root)

    app = FastAPI(title="Job Search Kit", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.system = system or RealSystem()
    app.state.tasks = TaskManager(app.state.system)
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

    @app.middleware("http")
    async def guard_and_log(request: Request, call_next: Handler) -> Response:
        token = request_id.set(uuid.uuid4().hex[:12])
        started = time.perf_counter()
        try:
            if _hostname(request.headers.get("host", "")) not in LOCAL_HOSTS:
                log.warning("rejected host", extra={"host": request.headers.get("host")})
                response: Response = JSONResponse({"error": "unknown host"}, status_code=400)
            elif request.method not in SAFE_METHODS and not _same_origin(request):
                log.warning("rejected cross-origin write", extra={"path": request.url.path})
                response = JSONResponse({"error": "cross-origin request refused"}, status_code=403)
            else:
                try:
                    response = await call_next(request)
                except Exception as exc:  # the single place unexpected errors become a page
                    log.exception("unhandled error", extra={"path": request.url.path})
                    response = render(
                        request,
                        "error.html",
                        {"title": "Something went wrong", "message": f"{type(exc).__name__}: {exc}"},
                        500,
                    )
            response.headers["X-Request-ID"] = request_id.get()
            log.info(
                "request",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
            return response
        finally:
            request_id.reset(token)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> Response:
        return render(
            request, "error.html", {"title": "Not available", "message": str(exc.detail)}, exc.status_code
        )

    @app.exception_handler(RequestValidationError)
    async def bad_input(request: Request, exc: RequestValidationError) -> Response:
        log.warning("invalid request input", extra={"path": request.url.path, "errors": len(exc.errors())})
        return render(
            request,
            "error.html",
            {"title": "That request was not valid", "message": "Go back and try again."},
            400,
        )

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/instance")
    async def instance() -> dict[str, str]:
        """Lets a second start of the kit find this one, and only for the same folder."""
        return {"app": "job-search-kit", "root": str(settings.root)}

    from app import routes, routes_setup

    app.include_router(routes.router)
    app.include_router(routes_setup.router)
    return app
