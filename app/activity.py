"""What a running step is doing right now, read from Claude's live output.

Steps that run Claude ask it for stream-json output: one JSON event per line, including every tool it
uses. The newest tool use becomes a plain line for the Set up page ("Reading your CV"). Output that is not
stream-json (the test search's run log) gives no activity, only the step's own text.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import PurePath
from typing import Any

# How long each step usually takes, shown next to the clock.
TYPICAL = {
    "profile-build": "usually 5 to 10 minutes",
    "profile-finish": "usually 2 to 5 minutes",
    "check": "usually under a minute",
    "test-search": "often 10 minutes or more",
    "schedule": "a few seconds",
    "unschedule": "a few seconds",
}

# Files Claude touches while building a profile, in the user's words.
FRIENDLY = {
    "cv.pdf": "your CV",
    "CLAUDE.md": "your profile",
    "01-candidate-profile.md": "your experience",
    "02-behavioral-profile.md": "how you work",
    "03-writing-style.md": "your writing style",
    "04-job-evaluation.md": "how jobs are scored for you",
    "05-cv-templates.md": "your CV template",
    "06-cover-letter-templates.md": "your cover-letter template",
    "07-interview-prep.md": "your career stories",
    "main_example.tex": "your CV",
    "search-queries.md": "your search terms",
    "config.yaml": "your settings",
    "config.example.yaml": "the settings form",
    "app-questions.json": "the questions for you",
    "app-answers.json": "your answers",
    "app-profile-result.json": "the summary",
    "setup.md": "the setup guide",
    "app-profile.md": "the setup guide",
}


@dataclass(frozen=True)
class Activity:
    actions: int  # tools used so far
    latest: str | None  # the newest one, in plain words
    readable: str  # the output as text, for "Show what happened"


def _name(path: object) -> str:
    if not isinstance(path, str) or not path:
        return "a file"
    base = PurePath(path.replace("\\", "/")).name
    return FRIENDLY.get(base, base)


def describe(tool: str, given: dict[str, Any]) -> str:
    """One tool use as a short line."""
    if tool == "Read":
        return f"Reading {_name(given.get('file_path'))}"
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        return f"Writing {_name(given.get('file_path'))}"
    if tool in ("Glob", "Grep", "LS"):
        return "Looking through your files"
    if tool in ("WebFetch", "WebSearch"):
        return "Looking something up online"
    if tool == "Bash":
        command = str(given.get("command", ""))
        if "config check" in command:
            return "Checking your settings"
        if "lualatex" in command or "xelatex" in command:
            return "Typesetting a PDF"
        return "Running a check"
    if tool in ("Task", "Agent"):
        return "Asking a helper to review"
    if tool == "TodoWrite":
        return "Planning the next steps"
    return "Working"


def parse(text: str) -> Activity:
    actions = 0
    latest: str | None = None
    lines: list[str] = []
    seen_json = False
    for raw in text.splitlines():
        try:
            event = json.loads(raw)
        except ValueError:
            if raw.strip():
                lines.append(raw)
            continue
        if not isinstance(event, dict):
            continue
        seen_json = True
        kind = event.get("type")
        if kind == "assistant":
            for block in (event.get("message") or {}).get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    actions += 1
                    given = block.get("input")
                    latest = describe(str(block.get("name", "")), given if isinstance(given, dict) else {})
                elif block.get("type") == "text" and str(block.get("text", "")).strip():
                    lines.append(str(block["text"]).strip())
        elif kind == "result":
            result = event.get("result")
            if isinstance(result, str) and result.strip():
                lines.append(result.strip())
            if event.get("is_error"):
                lines.append(f"Claude stopped: {event.get('subtype', 'error')}")
    readable = "\n\n".join(lines) if seen_json else text
    return Activity(actions, latest, readable)
