"""The installer build's rules: what never ships, what an upgrade must keep, and the [Files] entries."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_installer", ROOT / "scripts" / "build_installer.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_installer"] = module
    spec.loader.exec_module(module)
    return module


build = _load()


@pytest.mark.parametrize(
    "path",
    [
        "profile/config.yaml",
        "profile/app-answers.json",
        "documents/cv/cv.pdf",
        "documents/applications/initech/pipeline.json",
        "runs/python-path.txt",
        "artifacts/after-home.png",
        ".claude/launch.json",
        ".env",
    ],
)
def test_personal_and_local_files_never_ship(path: str) -> None:
    assert build.forbidden(["README.md", path]) == [path]


@pytest.mark.parametrize(
    "path", ["profile/README.md", "documents/README.md", "documents/cv/.gitkeep", ".env.example"]
)
def test_placeholders_and_examples_do_ship(path: str) -> None:
    assert build.forbidden([path]) == []


def test_the_real_payload_is_clean() -> None:
    paths = build.shipped_files()
    assert "app/__main__.py" in paths
    assert "packaging/icon.ico" in paths
    assert build.forbidden(paths) == []


@pytest.mark.parametrize(
    ("path", "kept"),
    [
        ("CLAUDE.md", True),
        (".claude/skills/job-application-assistant/01-candidate-profile.md", True),
        (".claude/skills/job-scraper/search-queries.md", True),
        ("cv/main_example.tex", True),
        (".agents/skills/linkedin-search/SKILL.md", True),
        (".agents/skills/linkedin-search/cli/src/cli.ts", False),
        ("app/static/style.css", False),
        (".claude/commands/setup.md", False),
    ],
)
def test_files_her_setup_edits_survive_upgrades(path: str, kept: bool) -> None:
    assert build.is_personalised(path) is kept


def test_files_section_entries() -> None:
    section = build.files_section(
        ["Install.bat", "CLAUDE.md", "app/static/fonts/Jersey10.woff2", "odd/{name}.txt"]
    )
    lines = section.splitlines()
    assert lines[0] == 'Source: "..\\build\\payload\\Install.bat"; DestDir: "{app}"; Flags: ignoreversion'
    assert lines[1] == (
        'Source: "..\\build\\payload\\CLAUDE.md"; DestDir: "{app}"; '
        "Flags: ignoreversion onlyifdoesntexist uninsneveruninstall"
    )
    assert lines[2] == (
        'Source: "..\\build\\payload\\app\\static\\fonts\\Jersey10.woff2"; '
        'DestDir: "{app}\\app\\static\\fonts"; Flags: ignoreversion'
    )
    assert lines[3].startswith(
        'Source: "..\\build\\payload\\odd\\{{name}.txt"'
    )  # a literal brace is not an Inno constant
