"""Read the kit's records through validated models (the dashboard's contract with jobkit's files)."""

from __future__ import annotations

import json
import logging
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from jobkit import config as cfgmod
from jobkit import root, runlog, store
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

log = logging.getLogger("app.data")

ALLOWED_FILE_DIRS = ("cv", "cover_letters", "documents/applications")
ALLOWED_FILE_TYPES = {".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/plain"}
STATUS_LABELS = {
    "drafted": "Waiting",
    "applied": "Applied",
    "interview": "Interview",
    "offer": "Offer",
    "rejected": "Rejected",
    "withdrawn": "Withdrawn",
    "skipped": "Skipped",
    "duplicate": "Duplicate",
}
EDITABLE_STATUSES = ("applied", "interview", "offer", "rejected", "withdrawn", "skipped")


def safe_url(value: object) -> str | None:
    """Only http(s) links reach a page; anything else (javascript:, data:, file:) is dropped."""
    if not isinstance(value, str) or not value.strip():
        return None
    parts = urlsplit(value.strip())
    return value.strip() if parts.scheme in ("http", "https") and parts.netloc else None


class Contact(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = None
    title: str | None = None
    linkedin: str | None = None
    email: str | None = None
    email_guessed: bool = False
    source: str | None = None

    @field_validator("linkedin", mode="before")
    @classmethod
    def _link(cls, value: object) -> str | None:
        return safe_url(value)


class Job(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    company: str
    role: str
    status: str = "drafted"
    score: int | None = None
    pay: str | None = None
    posting_url: str | None = None
    apply_url: str | None = None
    apply_via: str | None = None
    needs_account: bool | None = None
    blockers: list[str] = []
    todo: str = ""
    cv_pdf: str | None = None
    cover_pdf: str | None = None
    answers_file: str | None = None
    outreach_file: str | None = None
    contacts: list[Contact] = []
    gaps: list[str] = []
    drafted: str | None = None
    applied_on: str | None = None
    duplicate_of: str | None = None

    @field_validator("posting_url", "apply_url", mode="before")
    @classmethod
    def _links(cls, value: object) -> str | None:
        return safe_url(value)

    @field_validator("score", mode="before")
    @classmethod
    def _score(cls, value: object) -> object:
        return round(value) if isinstance(value, float) else value

    @property
    def link(self) -> str | None:
        return self.apply_url or self.posting_url

    @property
    def status_label(self) -> str:
        return STATUS_LABELS.get(self.status, self.status.title())

    @property
    def what_to_do(self) -> str:
        if self.todo:
            return self.todo
        if self.blockers:
            return "; ".join(self.blockers)
        return f"Apply on {self.apply_via or 'the link'} with the CV and cover letter."


class RunRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    mode: str | None = None
    status: str = "unknown"
    missed_days: int = 0
    started: str | None = None
    finished: str | None = None
    summary: dict[str, Any] = {}


@dataclass
class JobsResult:
    jobs: list[Job] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    def by_status(self, *statuses: str) -> list[Job]:
        return [j for j in self.jobs if j.status in statuses]


def load_jobs() -> JobsResult:
    result = JobsResult()
    for path, raw in store.load_jobs():
        job_id = path.parent.name
        try:
            job = Job.model_validate({**raw, "id": job_id, "status": store.effective_status(raw)})
        except ValidationError as exc:
            log.warning("invalid job record", extra={"job": job_id, "error": str(exc)})
            result.problems.append(f"{job_id}: the record could not be read ({exc.error_count()} problem(s))")
            continue
        result.jobs.append(job)
    result.jobs.sort(key=lambda j: (-(j.score or 0), j.company.lower()))
    return result


def get_job(job_id: str) -> Job | None:
    found = store.find_job(job_id)
    if not found:
        return None
    _, raw = found
    return Job.model_validate({**raw, "id": job_id, "status": store.effective_status(raw)})


def status_counts(jobs: list[Job]) -> Counter[str]:
    return Counter(j.status for j in jobs)


def recent_runs(n: int = 10) -> list[RunRecord]:
    runs = []
    for raw in runlog.recent(n):
        try:
            runs.append(RunRecord.model_validate(raw))
        except ValidationError as exc:
            log.warning("invalid run record", extra={"error": str(exc)})
    return runs


def run_log(run_id: str) -> str | None:
    """The text log of one run, or None. The ID must look like a run ID (no paths)."""
    if not run_id.replace("-", "").isdigit():
        return None
    path = root() / "runs" / "logs" / f"{run_id}.log"
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else None


@dataclass
class SettingsView:
    values: dict[str, Any] | None
    problem: str | None
    path: Path


def settings_view() -> SettingsView:
    try:
        return SettingsView(cfgmod.load(), None, cfgmod.config_path())
    except cfgmod.ConfigError as exc:
        return SettingsView(None, str(exc), cfgmod.config_path())


def profile_ready() -> bool:
    claude_md = root() / "CLAUDE.md"
    return claude_md.is_file() and "[YOUR_NAME]" not in claude_md.read_text(encoding="utf-8")


def setup_problems() -> list[str]:
    problems = []
    if not profile_ready():
        problems.append("Your profile is not set up yet: finish the steps on the Set up page.")
    view = settings_view()
    if view.problem:
        problems.append(view.problem.splitlines()[0])
    return problems


def resolve_file(relative: str) -> Path | None:
    """A kit output file the dashboard may serve, or None if it is not one."""
    base = root().resolve()
    candidate = (base / relative).resolve()
    if candidate.suffix.lower() not in ALLOWED_FILE_TYPES or not candidate.is_file():
        return None
    allowed = any(candidate.is_relative_to((base / d).resolve()) for d in ALLOWED_FILE_DIRS)
    return candidate if allowed else None


def file_href(relative: str | None) -> str | None:
    if not relative or resolve_file(relative) is None:
        return None
    return "/files/" + Path(relative).as_posix()


def read_text_file(relative: str | None) -> str | None:
    """A kit text file the dashboard may show (same rules as /files), or None."""
    path = resolve_file(relative) if relative else None
    return path.read_text(encoding="utf-8", errors="replace") if path else None


def outreach_text(job: Job) -> str | None:
    path = resolve_file(job.outreach_file) if job.outreach_file else None
    return path.read_text(encoding="utf-8", errors="replace") if path else None


def to_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, default=str)
