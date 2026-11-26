"""Property-based tests for the duplicate-detection core (jobkit.textnorm) and link filtering.

Invariants:
1. Role similarity is symmetric, between 0 and 1, and a title is always "similar" to itself.
2. Seniority and contract words never change the similarity of two titles.
3. Company normalisation is idempotent, and same_company is symmetric and reflexive.
4. folder_name only ever produces one safe path component ([a-z0-9_], no leading/trailing _).
5. safe_url only ever returns http(s) URLs with a host, and returns them unchanged.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from hypothesis import assume, given
from hypothesis import strategies as st
from jobkit.textnorm import (
    ROLE_FILLER,
    folder_name,
    norm_company,
    role_similarity,
    role_tokens,
    same_company,
    similar_role,
)

from app.data import safe_url

WORDS = st.sampled_from(
    [
        "data",
        "analyst",
        "engineer",
        "ai",
        "platform",
        "backend",
        "frontend",
        "full-stack",
        "ml",
        "product",
        "manager",
        "designer",
        "sre",
        "devops",
        "qa",
        "Inc.",
        "GmbH",
        "Ørsted",
        "café",
        "&",
        "(remote)",
        "-",
    ]
)
TITLES = st.lists(WORDS, min_size=1, max_size=6).map(" ".join)
FILLER = st.sampled_from(["Senior", "Sr.", "Junior", "Remote", "Contract", "(m/f/d)", "LATAM", "II"])


@given(TITLES, TITLES)
def test_similarity_is_symmetric_and_bounded(a: str, b: str) -> None:
    score = role_similarity(a, b)
    assert 0.0 <= score <= 1.0
    assert score == role_similarity(b, a)


@given(TITLES)
def test_a_title_is_similar_to_itself(a: str) -> None:
    assume(role_tokens(a))
    assert similar_role(a, a)


@given(TITLES, TITLES, FILLER)
def test_seniority_and_contract_words_never_change_similarity(a: str, b: str, filler: str) -> None:
    assert role_similarity(f"{filler} {a}", b) == role_similarity(a, b)


def test_filler_words_are_lowercase_tokens() -> None:
    assert all(w == w.lower() and " " not in w for w in ROLE_FILLER)


@given(st.text(max_size=40))
def test_company_normalisation_is_idempotent(name: str) -> None:
    once = norm_company(name)
    assert norm_company(once) == once


@given(st.text(max_size=30), st.text(max_size=30))
def test_same_company_is_symmetric(a: str, b: str) -> None:
    assert same_company(a, b) == same_company(b, a)


@given(st.text(alphabet=st.characters(categories=["L", "N"]), min_size=1, max_size=20))
def test_same_company_is_reflexive_for_real_names(name: str) -> None:
    assume(norm_company(name))
    assert same_company(name, name)


@given(st.text(max_size=40), st.text(max_size=40))
def test_folder_name_is_one_safe_path_component(company: str, role: str) -> None:
    try:
        name = folder_name(company, role)
    except ValueError:
        return
    assert re.fullmatch(r"[a-z0-9]+(_[a-z0-9]+)*", name)


@given(st.text(max_size=80))
def test_safe_url_only_lets_web_links_through(raw: str) -> None:
    result = safe_url(raw)
    if result is not None:
        parts = urlsplit(result)
        assert parts.scheme in ("http", "https")
        assert parts.netloc
        assert result == raw.strip()


@given(st.sampled_from(["javascript", "data", "file", "vbscript", "ftp"]), st.text(max_size=30))
def test_safe_url_drops_other_schemes_even_with_a_host(scheme: str, rest: str) -> None:
    assert safe_url(f"{scheme}://example.com/{rest}") is None


NAMES = st.sampled_from(["Fullstack", "Northwind", "Globex", "Initech", "Contoso", "Umbrella", "Vandelay"])
SUFFIX_WORDS = st.sampled_from(["Labs", "Industries", "Group", "Digital", "Health"])


@given(NAMES, SUFFIX_WORDS, st.booleans())
def test_same_company_is_symmetric_for_brand_extensions(name: str, extra: str, flip: bool) -> None:
    a, b = name, f"{name} {extra}"
    if flip:
        a, b = b, a
    assert same_company(a, b) == same_company(b, a)
    assert same_company(a, b)
