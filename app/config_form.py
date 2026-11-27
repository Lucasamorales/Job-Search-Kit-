"""The settings page's form over profile/config.yaml.

Only the fields listed here can be changed from the page. Everything else in the file (the permission
mode Claude runs with, the timeout, duplicate detection, hand edits) is left exactly as it was.
"""

from __future__ import annotations

import copy
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from jobkit import config as cfgmod
from jobkit.io_util import atomic_write_text, backup

log = logging.getLogger("app.config_form")

Kind = Literal["text", "lines", "list", "sites", "int", "number", "bool", "choice", "time"]


@dataclass(frozen=True)
class Field:
    name: str  # form field name: the config path joined with dots
    label: str
    kind: Kind
    example: str = ""  # shown inside the empty box, not as text under it
    help: str = ""  # only what the box can't say for itself
    choices: tuple[tuple[str, str], ...] = ()

    @property
    def path(self) -> tuple[str, ...]:
        return tuple(self.name.split("."))


@dataclass(frozen=True)
class Group:
    key: str
    title: str
    intro: str
    fields: tuple[Field, ...]


PERIODS = (("month", "per month"), ("year", "per year"), ("hour", "per hour"))
SKIP_FLAG_OK = (("skip", "Skip them"), ("flag", "Show them, marked for review"), ("ok", "They're fine"))

GROUPS: tuple[Group, ...] = (
    Group(
        "about",
        "About you",
        "Only used to fill in application forms. Blank means you answer it yourself.",
        (
            Field("candidate.full_name", "Full name", "text", "María Pérez"),
            Field("candidate.email", "Email", "text", "maria@gmail.com"),
            Field("candidate.phone", "Phone", "text", "+54 9 351 555 0000"),
            Field("candidate.location", "City and country", "text", "Rosario, Argentina"),
            Field("candidate.links.linkedin", "LinkedIn", "text", "linkedin.com/in/maria-perez"),
            Field("candidate.links.github", "GitHub", "text", "github.com/mariaperez"),
            Field("candidate.links.portfolio", "Portfolio or website", "text", "mariaperez.com"),
            Field(
                "candidate.work_authorization",
                "Where you can work without a visa",
                "text",
                "Argentina and the EU (Italian passport)",
            ),
            Field("candidate.notice_period", "How soon you can start", "text", "2 weeks"),
            Field("candidate.english_level", "English level", "text", "B2, fluent, native..."),
            Field("candidate.pay_expectation.min", "Pay you'd like: from", "number", "2500"),
            Field("candidate.pay_expectation.max", "Up to", "number", "3500"),
            Field("candidate.pay_expectation.currency", "Currency", "text", "USD"),
            Field("candidate.pay_expectation.period", "Per", "choice", choices=PERIODS),
        ),
    ),
    Group(
        "search",
        "What to look for",
        "",
        (
            Field(
                "search.roles",
                "Job titles",
                "lines",
                "Data Analyst\nBusiness Intelligence Analyst\nReporting Analyst",
                "One per line.",
            ),
            Field("search.languages", "Languages you can work in", "list", "es, en"),
            Field("search.locations.home_city", "Your city", "text", "Rosario"),
            Field("search.locations.country", "Your country", "text", "Argentina"),
            Field("search.locations.remote_ok", "Remote jobs are fine", "bool"),
            Field(
                "search.locations.remote_regions",
                "Remote jobs may be limited to",
                "list",
                "worldwide, latin america",
            ),
            Field(
                "search.locations.onsite_cities",
                "Cities where going to an office is fine",
                "list",
                "Rosario, Buenos Aires",
            ),
            Field(
                "search.locations.onsite_elsewhere",
                "Office jobs in another city of your country",
                "choice",
                choices=SKIP_FLAG_OK,
            ),
            Field(
                "search.locations.relocation",
                "Jobs that need you to move abroad",
                "choice",
                choices=SKIP_FLAG_OK,
            ),
        ),
    ),
    Group(
        "sites",
        "Job sites",
        "",
        (
            Field(
                "search.extra_sites",
                "Other sites to search",
                "sites",
                "computrabajo.com.ar\nbumeran.com.ar",
                "One per line. Any job site works.",
            ),
        ),
    ),
    Group(
        "filters",
        "Which jobs get a CV and cover letter",
        "Each job gets a score from 0 to 100 for how well it fits you.",
        (
            Field("filters.min_score", "Lowest score worth a CV", "int", "60", "60 is a good fit."),
            Field("filters.pay_floor.amount", "Skip jobs that pay less than", "number", "No limit"),
            Field("filters.pay_floor.currency", "Currency", "text", "USD"),
            Field("filters.pay_floor.period", "Per", "choice", choices=PERIODS),
            Field("volume.max_drafts_per_run", "New CVs per day", "int", "5"),
            Field("volume.max_waiting", "Pause when this many are waiting", "int", "15"),
            Field("filters.company_cooldown_days", "Days between jobs at the same company", "int", "5"),
            Field("filters.rejection_cooldown_days", "Days to skip a company after a no", "int", "90"),
        ),
    ),
    Group(
        "writing",
        "Writing",
        "",
        (
            Field(
                "writing.gap_policy",
                "When a job asks for something you don't have",
                "choice",
                choices=(
                    ("honest_bridge", "Say so honestly in one line"),
                    ("omit", "Leave it out and list it for interview prep"),
                ),
            ),
            Field("writing.answers_file", "Also write answers for the application form", "bool"),
            Field("contacts.enabled", "Find 1-2 people to contact at each company", "bool"),
            Field("contacts.outreach_drafts", "Write a short message for them (never sent)", "bool"),
        ),
    ),
    Group(
        "tracker",
        "Spreadsheet",
        "For Google Sheets, save it inside your Google Drive folder.",
        (
            Field(
                "tracker.backend",
                "Type",
                "choice",
                choices=(("excel", "Excel / Google Sheets"), ("csv", "Plain CSV")),
            ),
            Field("tracker.path", "Where it's saved", "text", "G:/My Drive/Job Search/Job Tracker.xlsx"),
        ),
    ),
    Group(
        "email",
        "Email check",
        "Read-only. Connect Gmail to your Claude account first (claude.ai, Settings, Connectors).",
        (
            Field("email.enabled", "Look for 'thanks for applying' emails", "bool"),
            Field(
                "email.mode",
                "When it finds one",
                "choice",
                choices=(
                    ("propose", "Tell me, and I'll mark it myself"),
                    ("mark_applied", "Mark the job as applied for me"),
                ),
            ),
        ),
    ),
    Group(
        "schedule",
        "When to run",
        "",
        (Field("run.time", "Every day at", "time", "09:30"),),
    ),
)


FIELDS: dict[str, Field] = {f.name: f for g in GROUPS for f in g.fields}


def _get(cfg: dict[str, Any], path: tuple[str, ...]) -> Any:
    node: Any = cfg
    for key in path:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def _set(cfg: dict[str, Any], path: tuple[str, ...], value: Any) -> None:
    node = cfg
    for key in path[:-1]:
        child = node.get(key)
        if not isinstance(child, dict):
            child = {}
            node[key] = child
        node = child
    node[path[-1]] = value


def form_values(cfg: dict[str, Any]) -> dict[str, str]:
    """What each input shows: the merged config's values as text."""
    values: dict[str, str] = {}
    for f in FIELDS.values():
        value = _get(cfg, f.path)
        if f.kind in ("lines", "sites"):
            values[f.name] = "\n".join(str(v) for v in value or [])
        elif f.kind == "list":
            values[f.name] = ", ".join(str(v) for v in value or [])
        elif f.kind == "bool":
            values[f.name] = "on" if value else ""
        elif value is None:
            values[f.name] = ""
        else:
            values[f.name] = str(value)
    return values


@dataclass
class Parsed:
    changes: dict[tuple[str, ...], Any] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


def _number(raw: str, whole: bool) -> int | float | None:
    text = raw.strip().replace(",", "")
    if not text:
        return None
    value = float(text)
    if whole or value.is_integer():
        if not value.is_integer():
            raise ValueError
        return int(value)
    return value


def _site(line: str) -> str:
    """A pasted address becomes what a site: search needs: no https://, no www., no trailing slash."""
    site = re.sub(r"(?i)^[a-z]+://", "", line.strip()).split("?")[0].split("#")[0].rstrip("/")
    site = re.sub(r"(?i)^www\.", "", site)
    host, _, path = site.partition("/")
    site = host.lower() + ("/" + path if path else "")
    if not cfgmod.SITE.fullmatch(site):
        raise ValueError
    return site


def parse(form: dict[str, str]) -> Parsed:
    """Turn submitted text into config values. Unknown form names are ignored."""
    out = Parsed()
    for name, f in FIELDS.items():
        raw = form.get(name, "")
        try:
            value: Any
            if f.kind == "bool":
                value = raw == "on"
            elif f.kind == "lines":
                value = [line.strip() for line in raw.splitlines() if line.strip()]
            elif f.kind == "list":
                value = [part.strip() for part in raw.split(",") if part.strip()]
            elif f.kind == "sites":
                value = [_site(line) for line in raw.splitlines() if line.strip()]
            elif f.kind == "int":
                value = _number(raw, whole=True)
                if value is None or value < 0:
                    raise ValueError
            elif f.kind == "number":
                value = _number(raw, whole=False)
                if value is not None and value < 0:
                    raise ValueError
            elif f.kind == "choice":
                allowed = {c for c, _ in f.choices}
                if raw not in allowed:
                    raise ValueError
                value = raw
            elif f.kind == "time":
                value = raw.strip()
                if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
                    raise ValueError
            else:
                value = raw.strip()
        except ValueError:
            out.errors[name] = {
                "int": "Use a whole number of 0 or more.",
                "number": "Use a number, or leave it blank.",
                "time": "Use 24-hour time, like 09:30.",
                "choice": "Pick one of the options.",
                "sites": "Write each site like computrabajo.com.ar, one per line.",
            }.get(f.kind, "This value can't be used.")
            continue
        out.changes[f.path] = value
    return out


def _read_user_file() -> dict[str, Any]:
    path = cfgmod.config_path()
    if not path.exists():
        return {}
    try:
        data = cfgmod._yaml().safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # any YAML syntax error; the page shows it instead of crashing
        raise cfgmod.ConfigError(f"profile/config.yaml could not be read: {exc}") from exc
    if not isinstance(data, dict):
        raise cfgmod.ConfigError("profile/config.yaml must contain settings (key: value lines)")
    return data


HEADER = (
    "# Job Search Kit settings. The dashboard's Settings page edits this file; you can also edit it by\n"
    "# hand. Defaults for anything missing come from config/config.example.yaml.\n"
)


def save(changes: dict[tuple[str, ...], Any]) -> list[str]:
    """Apply changes to the user's file and write it; return problems (nothing is written if any)."""
    try:
        user = _read_user_file()
    except cfgmod.ConfigError:
        # A file that can't be read is backed up below and replaced by what the page sent.
        user = {}
    updated = copy.deepcopy(user)
    updated.setdefault("version", 1)
    for key, value in changes.items():
        _set(updated, key, value)
    problems = cfgmod.validate(cfgmod._merge(cfgmod.defaults(), updated))
    if problems:
        return problems
    path = cfgmod.config_path()
    backup(path, keep=10)
    text = HEADER + cfgmod._yaml().safe_dump(updated, sort_keys=False, allow_unicode=True)
    atomic_write_text(path, text)
    log.info("settings saved", extra={"fields": len(changes)})
    return []


def current() -> dict[str, Any]:
    """The merged config even when it is not valid yet, so the form can always be shown."""
    return cfgmod._merge(cfgmod.defaults(), _read_user_file())
