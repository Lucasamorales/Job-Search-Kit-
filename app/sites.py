"""Turn job sites on and off: the `enabled:` line in each site skill's SKILL.md front matter."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from jobkit import root
from jobkit.io_util import atomic_write_text

log = logging.getLogger("app.sites")

# The sites the page offers, in the order shown: key, name, short tag, and the longer note shown on hover.
# Remotive stays off and is not offered: its site asks automated tools not to use its feed.
SITES: tuple[tuple[str, str, str, str], ...] = (
    (
        "linkedin-search",
        "LinkedIn",
        "any country",
        "LinkedIn's terms discourage automated access; it reads only public listings, slowly.",
    ),
    ("freehire-search", "freehire", "any country", "Any country."),
    ("himalayas-search", "Himalayas", "remote", "Remote jobs, any country."),
    ("weworkremotely-search", "We Work Remotely", "remote", "Remote jobs, any country."),
    ("remoteok-search", "Remote OK", "remote, tech", "Remote jobs, mostly tech."),
    ("getonbrd-search", "Get on Board", "Latin America", "Latin America, mostly tech."),
    ("startupsargentina-search", "Startups Argentina", "Argentina", "Argentina."),
    ("jobindex-search", "Jobindex", "Denmark", "Denmark."),
    ("jobnet-search", "Jobnet", "Denmark", "Denmark."),
    ("jobbank-search", "Jobbank", "Denmark", "Denmark."),
    ("jobdanmark-search", "Jobdanmark", "Denmark", "Denmark."),
)
ENABLED_LINE = re.compile(r"^enabled:\s*(true|false)\b", re.MULTILINE)


@dataclass(frozen=True)
class Site:
    key: str
    label: str
    short: str
    covers: str
    enabled: bool


def _skill_file(key: str) -> Path:
    return root() / ".agents" / "skills" / key / "SKILL.md"


def _front_matter(text: str) -> tuple[int, int] | None:
    """Start and end offsets of the front matter block, or None."""
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end != -1 and text[end - 1] == "\r":
        end -= 1
    return (0, end) if end != -1 else None


def list_sites() -> list[Site]:
    sites = []
    for key, label, short, covers in SITES:
        path = _skill_file(key)
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        span = _front_matter(text)
        match = ENABLED_LINE.search(text, 0, span[1]) if span else None
        sites.append(Site(key, label, short, covers, bool(match and match.group(1) == "true")))
    return sites


def set_enabled(wanted: set[str]) -> int:
    """Make exactly the sites in `wanted` enabled (among those offered). Returns how many changed."""
    changed = 0
    for site in list_sites():
        on = site.key in wanted
        if on == site.enabled:
            continue
        path = _skill_file(site.key)
        # Keep the file's own line endings: only the true/false word changes.
        with path.open(encoding="utf-8", newline="") as fh:
            text = fh.read()
        span = _front_matter(text)
        match = ENABLED_LINE.search(text, 0, span[1]) if span else None
        if match is None:
            log.warning("site has no enabled line", extra={"site": site.key})
            continue
        new = text[: match.start(1)] + ("true" if on else "false") + text[match.end(1) :]
        atomic_write_text(path, new, newline="")
        changed += 1
    if changed:
        log.info("job sites changed", extra={"changed": changed})
    return changed
