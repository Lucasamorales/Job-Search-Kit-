"""Turn a job's form answers (answers.txt) and message drafts (outreach.md) into cards for the app.

Claude writes both as loosely structured text (08-application-forms.md, daily-run.md): banner lines of
==== around a section title, ---- between questions, "Label: value" rows for plain form fields, and
[NOTE TO SELF: ...] reminders that must never be pasted into a form. Anything that doesn't fit the pattern
still becomes a card holding the text as written, so an unusual file never breaks the page.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

BANNER = re.compile(r"^\s*={5,}\s*$")
DIVIDER = re.compile(r"^\s*-{5,}\s*$")
FIELD = re.compile(r"^\s*([^:\n]{1,60}?)\*?:\s+(\S.*)$")
NOTE_START = re.compile(r"^\s*\[\s*NOTE TO SELF\b", re.IGNORECASE)


@dataclass
class Card:
    question: str = ""
    answer: str = ""  # what the Copy button copies
    fields: list[tuple[str, str]] = field(default_factory=list)  # "Label: value" rows, each copyable
    notes: list[str] = field(default_factory=list)  # reminders, never copied


@dataclass
class Section:
    title: str
    cards: list[Card] = field(default_factory=list)


@dataclass
class Answers:
    intro: list[str]
    sections: list[Section]

    @property
    def empty(self) -> bool:
        return not any(s.cards for s in self.sections)


def _split_notes(lines: list[str]) -> tuple[list[str], list[str]]:
    """Take [NOTE TO SELF: ...] blocks (one or more lines, up to the closing bracket) out of the text."""
    kept: list[str] = []
    notes: list[str] = []
    current: list[str] | None = None
    for line in lines:
        if current is None and NOTE_START.match(line):
            current = []
        if current is not None:
            current.append(line.strip())
            if line.rstrip().endswith("]"):
                text = " ".join(current).strip()
                text = (
                    re.sub(r"^\[\s*NOTE TO SELF\s*:?\s*", "", text, flags=re.IGNORECASE).rstrip("]").strip()
                )
                notes.append(text)
                current = None
            continue
        kept.append(line)
    if current:  # a note that never closed: keep it as a note rather than lose it or paste it
        notes.append(" ".join(current))
    return kept, notes


def _trim(lines: list[str]) -> list[str]:
    while lines and not lines[0].strip():
        lines = lines[1:]
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    return lines


def _card(block: list[str]) -> Card | None:
    lines, notes = _split_notes(block)
    lines = _trim(lines)
    if not lines:
        return Card(notes=notes) if notes else None
    # A question is the opening line(s) up to one ending in "?", if that happens near the top.
    for end in range(min(3, len(lines))):
        if lines[end].rstrip().endswith("?") and end + 1 < len(lines):
            answer = "\n".join(_trim(lines[end + 1 :])).strip()
            return Card(question=" ".join(x.strip() for x in lines[: end + 1]), answer=answer, notes=notes)
    filled = [line for line in lines if line.strip()]
    matches = [FIELD.match(line) for line in filled]
    if len(filled) >= 2 and all(matches):
        return Card(fields=[(m.group(1).strip(), m.group(2).strip()) for m in matches if m], notes=notes)
    return Card(answer="\n".join(lines).strip(), notes=notes)


def _blocks(lines: list[str]) -> list[list[str]]:
    blocks: list[list[str]] = [[]]
    for line in lines:
        if DIVIDER.match(line):
            blocks.append([])
        else:
            blocks[-1].append(line)
    return blocks


def parse_answers(text: str) -> Answers:
    lines = text.replace("\r\n", "\n").split("\n")
    # Sections: a title line between two banner lines, then everything up to the next banner pair.
    intro: list[str] = []
    sections: list[Section] = []
    body: list[str] = []
    title: str | None = None
    i = 0
    while i < len(lines):
        if BANNER.match(lines[i]) and i + 2 < len(lines) and BANNER.match(lines[i + 2]):
            if title is None:
                intro = body
            else:
                sections.append(Section(title, [c for c in map(_card, _blocks(body)) if c]))
            title, body = lines[i + 1].strip(), []
            i += 3
            continue
        if not BANNER.match(lines[i]):
            body.append(lines[i])
        i += 1
    if title is None:
        # No banners: the whole file is one untitled section of questions.
        sections.append(Section("", [c for c in map(_card, _blocks(lines)) if c]))
    else:
        sections.append(Section(title, [c for c in map(_card, _blocks(body)) if c]))
    return Answers(intro=[x.strip() for x in _trim(intro)], sections=[s for s in sections if s.cards])


@dataclass
class Draft:
    title: str
    text: str  # the message as written, copied by the Copy button
    copyable: bool


MESSAGE_WORDS = ("note", "email", "message", "dm", "inmail")


def parse_outreach(text: str) -> tuple[list[str], list[Draft]]:
    """(intro lines, one draft per '## ' section). Message sections can be copied; lists of contacts can't."""
    intro: list[str] = []
    drafts: list[Draft] = []
    title: str | None = None
    body: list[str] = []

    def close() -> None:
        if title is not None and _trim(body):
            copyable = any(word in title.lower() for word in MESSAGE_WORDS)
            drafts.append(Draft(title, "\n".join(_trim(body)), copyable))

    for line in text.replace("\r\n", "\n").split("\n"):
        if line.startswith("## "):
            close()
            title, body = line[3:].strip(), []
        elif line.startswith("# ") and title is None:
            continue  # the file's own heading; the page has one
        elif title is None:
            intro.append(line)
        else:
            body.append(line)
    close()
    if title is None and _trim(intro):  # no headings: one message
        return [], [Draft("Message", "\n".join(_trim(intro)), True)]
    return [x for x in _trim(intro) if x.strip()], drafts
