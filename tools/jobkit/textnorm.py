"""Company and role-title normalisation for duplicate detection.

Two goals pull against each other:
- a repost of a job already applied to (same company, reworded title) must be caught;
- a different job at the same company ("AI Engineer" vs "AI Platform Engineer") must not be hidden.

A hidden real job is the costlier mistake (it is never shown again), while a missed repost is
shown with a "you already applied to this company" heads-up. So the match is deliberately
strict, and the threshold is a setting (dedup.role_similarity). tests/test_jobkit_dedup.py
holds the labelled cases in both directions.
"""

from __future__ import annotations

import re
import unicodedata

COMPANY_SUFFIXES = {
    "inc",
    "llc",
    "ltd",
    "limited",
    "sa",
    "srl",
    "sas",
    "sl",
    "slu",
    "gmbh",
    "ag",
    "ab",
    "as",
    "aps",
    "oy",
    "bv",
    "nv",
    "corp",
    "corporation",
    "co",
    "company",
    "the",
    "plc",
    "pty",
    "spa",
    "sarl",
    "kk",
}

# Words that never tell two jobs apart: seniority, contract type, location boilerplate, and
# small function words in the languages postings commonly use.
ROLE_FILLER = {
    # seniority / level
    "senior",
    "sr",
    "ssr",
    "semi",
    "semisenior",
    "junior",
    "jr",
    "mid",
    "midlevel",
    "level",
    "entry",
    "i",
    "ii",
    "iii",
    "iv",
    "1",
    "2",
    "3",
    # contract / place
    "remote",
    "remoto",
    "remota",
    "hybrid",
    "hibrido",
    "onsite",
    "contract",
    "contractor",
    "freelance",
    "full",
    "time",
    "fulltime",
    "part",
    "parttime",
    "permanent",
    "temporary",
    "m",
    "f",
    "d",
    "w",
    "x",
    "latam",
    "emea",
    "apac",
    "worldwide",
    "global",
    "anywhere",
    # function words (en, es, pt, fr, de, da, it)
    "the",
    "a",
    "an",
    "of",
    "and",
    "with",
    "for",
    "in",
    "at",
    "to",
    "or",
    "only",
    "de",
    "del",
    "la",
    "el",
    "los",
    "las",
    "en",
    "con",
    "y",
    "para",
    "e",
    "do",
    "da",
    "dos",
    "das",
    "com",
    "le",
    "les",
    "des",
    "et",
    "pour",
    "und",
    "der",
    "die",
    "fur",
    "og",
    "til",
    "med",
    "il",
    "per",
}

# Whole-word expansions applied before comparing.
ROLE_SYNONYMS = {
    "fde": "forward deployed engineer",
    "ml": "machine learning",
    "swe": "software engineer",
    "sde": "software engineer",
    "qa": "quality assurance",
    "ux": "user experience",
    "ui": "user interface",
    "pm": "product manager",
    "bi": "business intelligence",
}
PHRASES = [
    (r"full[\s-]+stack", "fullstack"),
    (r"front[\s-]+end", "frontend"),
    (r"back[\s-]+end", "backend"),
    (r"forward[\s-]+deployed", "forward deployed"),
    (r"dev[\s-]*ops", "devops"),
    (r"ml[\s-]*ops", "mlops"),
]


def fold(text: str) -> str:
    """Lowercase and strip accents (Ørsted -> orsted, São Paulo -> sao paulo)."""
    text = (text or "").lower().replace("ø", "o").replace("æ", "ae").replace("å", "a").replace("ß", "ss")
    text = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def norm_company(name: str, aliases: dict[str, str] | None = None) -> str:
    text = fold(name)
    # Letter abbreviations: "A/S" -> "as", "S.A." -> "sa", "S.R.L." -> "srl"
    text = re.sub(r"\b(?:[a-z][./]){1,3}[a-z]\b\.?", lambda m: re.sub(r"[./]", "", m.group(0)), text)
    words = re.sub(r"[^a-z0-9 ]+", " ", text).split()
    norm = " ".join(w for w in words if w not in COMPANY_SUFFIXES)
    return (aliases or {}).get(norm, norm)


def same_company(a: str, b: str, aliases: dict[str, str] | None = None) -> bool:
    a, b = norm_company(a, aliases), norm_company(b, aliases)
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    # "Fullstack" vs "Fullstack Labs": whole-word prefix, and long enough not to be a common word.
    return len(short) >= 6 and (long_.startswith(short + " ") or long_.endswith(" " + short))


def role_tokens(role: str) -> set[str]:
    text = fold(role)
    for pattern, repl in PHRASES:
        text = re.sub(pattern, repl, text)
    words = re.sub(r"[^a-z0-9 ]+", " ", text).split()
    expanded: list[str] = []
    for w in words:
        expanded.extend(ROLE_SYNONYMS.get(w, w).split())
    return {w for w in expanded if w not in ROLE_FILLER}


def role_similarity(a: str, b: str) -> float:
    ta, tb = role_tokens(a), role_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def similar_role(a: str, b: str, threshold: float = 0.75) -> bool:
    return role_similarity(a, b) >= threshold


def norm_role(role: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", fold(role)).split())


def folder_name(company: str, role: str) -> str:
    """documents/README.md "Subfolder naming": <company>_<role>, lowercase, [a-z0-9_] only."""
    raw = fold(f"{company}_{role}").replace(" ", "_")
    raw = re.sub(r"[^a-z0-9_]", "", raw)
    raw = re.sub(r"_+", "_", raw).strip("_")
    if not raw:
        raise ValueError("company and role contain no letters or digits")
    return raw
