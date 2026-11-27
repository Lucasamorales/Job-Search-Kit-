"""Search, filter, sort and page a list of jobs (To Apply and Applications).

Everything comes from the page's address (?q=...&page=2), so a filtered list can be refreshed, bookmarked
or returned to after pressing a button. Values that don't fit are ignored, never echoed.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from urllib.parse import parse_qsl, urlencode

from app.data import Job

PAGE_SIZE = 10
SCORE_CHOICES = (0, 60, 70, 80)
MAX_TEXT = 80

SORT_LABELS = {
    "score": "Best match",
    "newest": "Newest",
    "company": "Company A-Z",
    "status": "Interviews first",
}
_STATUS_ORDER = {"interview": 0, "offer": 0, "applied": 1, "drafted": 2}
_KEYS: dict[str, Callable[[Job], tuple[object, ...]]] = {
    "score": lambda j: (-(j.score or 0), j.company.lower()),
    "company": lambda j: (j.company.lower(), j.role.lower()),
    "status": lambda j: (_STATUS_ORDER.get(j.status, 3), -(j.score or 0), j.company.lower()),
}


@dataclass(frozen=True)
class Query:
    q: str = ""
    via: str = ""
    status: str = ""
    min_score: int = 0
    sort: str = "score"
    page: int = 1

    @property
    def filtered(self) -> bool:
        return bool(self.q or self.via or self.status or self.min_score)

    def params(self, default_sort: str = "score", page: int | None = None) -> str:
        """The query string for this list (only what differs from the defaults), optionally another page."""
        page = self.page if page is None else page
        pairs = [
            ("q", self.q),
            ("via", self.via),
            ("status", self.status),
            ("min_score", str(self.min_score) if self.min_score else ""),
            ("sort", self.sort if self.sort != default_sort else ""),
            ("page", str(page) if page > 1 else ""),
        ]
        return urlencode([(k, v) for k, v in pairs if v])


def parse(params: Mapping[str, str], sorts: tuple[str, ...], statuses: tuple[str, ...] = ()) -> Query:
    """A Query from the address; anything unknown or malformed falls back to the default."""

    def text(name: str) -> str:
        return " ".join(params.get(name, "").split())[:MAX_TEXT]

    def number(name: str, default: int) -> int:
        raw = params.get(name, "")
        return int(raw) if raw.isdigit() and len(raw) <= 6 else default

    score = number("min_score", 0)
    status = params.get("status", "")
    sort = params.get("sort", "")
    return Query(
        q=text("q"),
        via=text("via"),
        status=status if status in statuses else "",
        min_score=score if score in SCORE_CHOICES else 0,
        sort=sort if sort in sorts else sorts[0],
        page=max(1, number("page", 1)),
    )


def parse_string(query_string: str, sorts: tuple[str, ...], statuses: tuple[str, ...] = ()) -> Query:
    return parse(dict(parse_qsl(query_string[:500])), sorts, statuses)


@dataclass
class Page:
    items: list[Job]
    query: Query
    total: int  # matching the filters
    unfiltered: int  # in the list before filtering
    pages: int
    via_options: list[str]

    @property
    def first(self) -> int:
        return (self.query.page - 1) * PAGE_SIZE + 1 if self.items else 0

    @property
    def last(self) -> int:
        return self.first + len(self.items) - 1 if self.items else 0


def _matches(job: Job, query: Query) -> bool:
    if query.q:
        haystack = f"{job.company} {job.role}".casefold()
        if not all(word in haystack for word in query.q.casefold().split()):
            return False
    if query.via and (job.apply_via or "") != query.via:
        return False
    if query.status and job.status != query.status:
        return False
    return not (query.min_score and (job.score or 0) < query.min_score)


def select(jobs: list[Job], query: Query) -> Page:
    """Filter, sort and cut one page; a page past the end shows the last page instead."""
    matching = [j for j in jobs if _matches(j, query)]
    if query.sort == "newest":
        matching.sort(key=_KEYS["score"])
        matching.sort(key=lambda j: j.applied_on or j.drafted or "", reverse=True)
    else:
        matching.sort(key=_KEYS.get(query.sort, _KEYS["score"]))
    pages = max(1, -(-len(matching) // PAGE_SIZE))
    query = replace(query, page=min(query.page, pages))
    start = (query.page - 1) * PAGE_SIZE
    return Page(
        items=matching[start : start + PAGE_SIZE],
        query=query,
        total=len(matching),
        unfiltered=len(jobs),
        pages=pages,
        via_options=sorted({j.apply_via for j in jobs if j.apply_via}, key=str.casefold),
    )
