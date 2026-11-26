"""The email safety rail: the daily run may only READ Gmail.

The project settings (.claude/settings.json) allow three read tools and deny every other
Gmail tool, so a run never even sees a tool that could send, reply, draft, delete or label.
`check_settings()` verifies that statically; `/doctor --live` asks a real headless session
which Gmail tools it can see, and fails closed on any tool that is neither read-only nor denied
(e.g. one Google adds later).
"""

from __future__ import annotations

import json
from typing import Any

from . import root

GMAIL_PREFIX = "mcp__claude_ai_Gmail__"
GMAIL_READ = {"search_threads", "get_thread", "get_message", "list_labels"}
GMAIL_WRITE = {
    "apply_sensitive_message_label",
    "apply_sensitive_thread_label",
    "create_draft",
    "create_label",
    "delete_draft",
    "delete_label",
    "download_gmail_attachment",
    "forward",
    "get_draft",
    "label_message",
    "label_thread",
    "list_drafts",
    "mark_message_spam",
    "mark_thread_spam",
    "reply",
    "send_message",
    "trash_message",
    "trash_thread",
    "unlabel_message",
    "unlabel_thread",
    "unmark_message_spam",
    "unmark_thread_spam",
    "untrash_message",
    "untrash_thread",
    "update_draft",
    "update_label",
    "update_message_labels",
}
SERVERS_DENIED = {"mcp__claude-in-chrome", "mcp__claude_ai_Google_Calendar"}


def settings() -> dict[str, Any]:
    data = json.loads((root() / ".claude" / "settings.json").read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(".claude/settings.json must hold a JSON object")
    return data


def check_settings() -> list[str]:
    """Problems with the static rail; empty means every known write tool is denied."""
    perms = settings().get("permissions", {})
    deny, allow = set(perms.get("deny", [])), set(perms.get("allow", []))
    problems = []
    for tool in sorted(GMAIL_WRITE):
        if GMAIL_PREFIX + tool not in deny and GMAIL_PREFIX.rstrip("_") not in deny:
            problems.append(f"Gmail tool {tool} is not denied in .claude/settings.json")
    for entry in allow:
        if entry.startswith(GMAIL_PREFIX) and entry[len(GMAIL_PREFIX) :] not in GMAIL_READ:
            problems.append(f"{entry} is allowed but is not a read-only tool")
    for server in SERVERS_DENIED:
        if server not in deny:
            problems.append(f"{server} should be denied (the kit never needs it)")
    return problems


def classify_live(tool_names: list[str]) -> dict[str, Any]:
    """Given the Gmail tool names a live session can see, fail closed on anything not read-only."""
    seen = {t[len(GMAIL_PREFIX) :] for t in tool_names if t.startswith(GMAIL_PREFIX)}
    return {
        "visible": sorted(seen),
        "write_tools_visible": sorted(seen & GMAIL_WRITE),
        "unknown_tools_visible": sorted(seen - GMAIL_WRITE - GMAIL_READ),
        "ok": not (seen - GMAIL_READ),
    }
