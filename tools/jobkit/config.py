"""Load and validate profile/config.yaml.

Every threshold the daily run uses lives in that one file. Defaults come from
config/config.example.yaml, so a missing key falls back to the shipped value
instead of crashing.
"""

from __future__ import annotations

import copy
import os
import re
from pathlib import Path
from types import ModuleType
from typing import Any

from . import root


def example_path() -> Path:
    return root() / "config" / "config.example.yaml"


def config_path() -> Path:
    return Path(os.environ.get("JOBKIT_CONFIG") or root() / "profile" / "config.yaml")


class ConfigError(Exception):
    """The config file is missing or holds a value the pipeline cannot use."""


def _yaml() -> ModuleType:
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - install step covers it
        raise ConfigError(
            "PyYAML is not installed. Run the installer again, or: python -m pip install -r requirements.txt"
        ) from exc
    return yaml


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def defaults() -> dict[str, Any]:
    data = _yaml().safe_load(example_path().read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


CHOICES = {
    ("search", "locations", "onsite_elsewhere"): {"skip", "flag", "ok"},
    ("search", "locations", "relocation"): {"skip", "flag", "ok"},
    ("writing", "cv_template"): {"moderncv", "harvard-one-page"},
    ("writing", "gap_policy"): {"honest_bridge", "omit"},
    ("tracker", "backend"): {"excel", "csv"},
    ("email", "mode"): {"propose", "mark_applied"},
    ("run", "mode"): {"dry_run", "draft"},
    ("run", "permission_mode"): {"auto", "dontAsk", "acceptEdits"},
    ("candidate", "pay_expectation", "period"): {"month", "year", "hour"},
    ("filters", "pay_floor", "period"): {"month", "year", "hour"},
}
NON_NEGATIVE_INTS = [
    ("filters", "min_score"),
    ("filters", "company_cooldown_days"),
    ("filters", "rejection_cooldown_days"),
    ("volume", "max_drafts_per_run"),
    ("volume", "max_waiting"),
    ("volume", "rank_limit"),
    ("contacts", "max_per_job"),
    ("tracker", "backups_to_keep"),
    ("run", "timeout_minutes"),
]


# A web address without the https:// part: a domain, optionally with a path (it becomes a site: search).
SITE = re.compile(
    r"(?i)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+(?:/[\w\-./]*)?"
)


def _get(cfg: dict[str, Any], path: tuple[str, ...]) -> Any:
    node: Any = cfg
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return node


def validate(cfg: dict[str, Any]) -> list[str]:
    """Plain-language problems; an empty list means the config is usable."""
    problems: list[str] = []
    if cfg.get("version") != 1:
        problems.append("version must be 1")
    for path, allowed in CHOICES.items():
        value = _get(cfg, path)
        if value is not None and value not in allowed:
            problems.append(f"{'.'.join(path)} is {value!r}; use one of: {', '.join(sorted(allowed))}")
    for path in NON_NEGATIVE_INTS:
        value = _get(cfg, path)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            problems.append(f"{'.'.join(path)} must be a whole number of 0 or more (got {value!r})")
    score = _get(cfg, ("filters", "min_score"))
    if isinstance(score, int) and score > 100:
        problems.append("filters.min_score must be between 0 and 100")
    sim = _get(cfg, ("dedup", "role_similarity"))
    if not isinstance(sim, (int, float)) or isinstance(sim, bool) or not 0 < sim <= 1:
        problems.append(f"dedup.role_similarity must be a number above 0 and at most 1 (got {sim!r})")
    floor = _get(cfg, ("filters", "pay_floor", "amount"))
    if floor is not None and (not isinstance(floor, (int, float)) or floor < 0):
        problems.append("filters.pay_floor.amount must be empty (null) or a number")
    t = _get(cfg, ("run", "time"))
    if not isinstance(t, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t):
        problems.append(f"run.time must look like 09:30 (got {t!r})")
    roles = _get(cfg, ("search", "roles"))
    if not isinstance(roles, list):
        problems.append("search.roles must be a list of job titles")
    sites = _get(cfg, ("search", "extra_sites"))
    if sites is not None and (
        not isinstance(sites, list) or not all(isinstance(s, str) and SITE.fullmatch(s) for s in sites)
    ):
        problems.append("search.extra_sites must be a list of sites like computrabajo.com.ar")
    path = _get(cfg, ("tracker", "path"))
    if not isinstance(path, str) or not path.strip():
        problems.append("tracker.path must be a file path")
    elif cfg.get("tracker", {}).get("backend") == "excel" and not path.lower().endswith(".xlsx"):
        problems.append("tracker.path must end in .xlsx when tracker.backend is excel")
    return problems


def _shown(path: Path) -> Path:
    return path.relative_to(root()) if path.is_relative_to(root()) else path


def load(require_file: bool = True) -> dict[str, Any]:
    """Return the merged config. Raises ConfigError with a plain message."""
    base = defaults()
    path = config_path()
    if not path.exists():
        if require_file:
            raise ConfigError(f"No settings file yet ({_shown(path)}). Run /setup first.")
        cfg = base
    else:
        try:
            user = _yaml().safe_load(path.read_text(encoding="utf-8")) or {}
        except Exception as exc:
            raise ConfigError(f"profile/config.yaml could not be read: {exc}") from exc
        if not isinstance(user, dict):
            raise ConfigError("profile/config.yaml must contain settings (key: value lines)")
        cfg = _merge(base, user)
    problems = validate(cfg)
    if problems:
        raise ConfigError("profile/config.yaml has problems:\n- " + "\n- ".join(problems))
    return cfg


def tracker_path(cfg: dict[str, Any]) -> Path:
    raw = os.environ.get("JOBKIT_TRACKER") or cfg["tracker"]["path"]
    return Path(os.path.expandvars(os.path.expanduser(raw)))
