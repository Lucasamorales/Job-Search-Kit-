"""Where a job is applied to, and whether that site needs an account.

Nothing here submits anything: the kit prepares documents and you apply yourself.
This only tells you what to expect when you open the link.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

# host suffix -> (name, needs an account, note)
SITES: dict[str, tuple[str, bool, str]] = {
    # Company applicant systems with public forms
    "jobs.ashbyhq.com": ("Ashby", False, "public form"),
    "ashbyhq.com": ("Ashby", False, "public form"),
    "boards.greenhouse.io": ("Greenhouse", False, "public form"),
    "job-boards.greenhouse.io": ("Greenhouse", False, "public form"),
    "jobs.lever.co": ("Lever", False, "public form"),
    "apply.workable.com": ("Workable", False, "public form"),
    "teamtailor.com": ("Teamtailor", False, "public form"),
    "recruitee.com": ("Recruitee", False, "public form"),
    "jobs.personio.de": ("Personio", False, "public form"),
    "jobs.personio.com": ("Personio", False, "public form"),
    "breezy.hr": ("Breezy", False, "public form"),
    "applytojob.com": ("JazzHR", False, "public form"),
    "bamboohr.com": ("BambooHR", False, "public form, check for extra questions"),
    "jobs.jobvite.com": ("Jobvite", False, "public form"),
    "rippling.com": ("Rippling", False, "public form"),
    "join.com": ("JOIN", False, "public form"),
    "manatal.com": ("Manatal", False, "public form"),
    # Systems that usually need an account
    "myworkdayjobs.com": ("Workday", True, "needs an account on the company's Workday site"),
    "workday.com": ("Workday", True, "needs an account"),
    "smartrecruiters.com": ("SmartRecruiters", True, "usually needs an account"),
    "icims.com": ("iCIMS", True, "needs an account"),
    "taleo.net": ("Taleo", True, "needs an account"),
    "successfactors.com": ("SuccessFactors", True, "needs an account"),
    # Job boards (apply on the board, or follow its link to the company)
    "linkedin.com": ("LinkedIn", True, "Easy Apply needs your LinkedIn login"),
    "indeed.com": ("Indeed", True, "needs your Indeed login"),
    "glassdoor.com": ("Glassdoor", True, "needs your Glassdoor login"),
    "wellfound.com": ("Wellfound", True, "needs your Wellfound login"),
    "ycombinator.com": ("Work at a Startup", True, "needs your YC login"),
    "getonbrd.com": ("Get on Board", True, "needs your Get on Board login"),
    "torre.ai": ("Torre", True, "needs a Torre account"),
    "djinni.co": ("Djinni", True, "needs a Djinni account"),
    "himalayas.app": ("Himalayas", False, "listing: follow its link to the company's form"),
    "weworkremotely.com": ("We Work Remotely", False, "listing: follow its link to the company's form"),
    "remoteok.com": ("Remote OK", False, "listing: follow its link to the company's form"),
    "remotive.com": ("Remotive", False, "listing: follow its link to the company's form"),
    "startupsargentina.com": ("Startups Argentina", False, "listing: follow its link to the company's form"),
    "freehire.me": ("freehire", False, "listing: follow its link to the company's form"),
    "jobindex.dk": ("Jobindex", False, "listing: follow its link to the company's form"),
    "jobnet.dk": ("Jobnet", False, "listing: follow its link to the company's form"),
}


def route_for(url: str) -> dict[str, Any]:
    host = (urlparse(url or "").hostname or "").lower()
    host = host[4:] if host.startswith("www.") else host
    for suffix, (name, needs_account, note) in SITES.items():
        if host == suffix or host.endswith("." + suffix):
            return {"apply_via": name, "needs_account": needs_account, "note": note, "host": host}
    return {
        "apply_via": host or "unknown",
        "needs_account": None,
        "note": "unfamiliar site: check it is the company's real careers page before entering anything",
        "host": host,
    }
