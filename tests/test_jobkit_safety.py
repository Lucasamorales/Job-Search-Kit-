"""The email rail: the project settings must deny every Gmail tool that can change or send mail.

Verified live (headless Claude Code, auto mode): a denied MCP tool is removed from the session's
tool list entirely, and a denied server (e.g. mcp__claude_ai_Google_Calendar) removes all its tools.
"""

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

from jobkit import safety  # noqa: E402


class EmailRail(unittest.TestCase):
    def test_settings_deny_every_write_tool(self):
        self.assertEqual([], safety.check_settings())

    def test_send_and_draft_are_denied_by_exact_name(self):
        deny = set(
            json.loads((REPO / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"][
                "deny"
            ]
        )
        for tool in ("send_message", "reply", "forward", "create_draft", "trash_message"):
            self.assertIn(safety.GMAIL_PREFIX + tool, deny)

    def test_read_and_write_lists_do_not_overlap(self):
        self.assertEqual(set(), safety.GMAIL_READ & safety.GMAIL_WRITE)

    def test_live_classification_fails_closed_on_unknown_tools(self):
        p = safety.GMAIL_PREFIX
        self.assertTrue(safety.classify_live([p + "search_threads", p + "get_thread"])["ok"])
        self.assertFalse(safety.classify_live([p + "search_threads", p + "send_message"])["ok"])
        verdict = safety.classify_live([p + "search_threads", p + "schedule_send_v2"])
        self.assertFalse(verdict["ok"])
        self.assertEqual(["schedule_send_v2"], verdict["unknown_tools_visible"])

    def test_daily_run_never_mentions_a_write_tool_as_usable(self):
        text = (REPO / ".claude" / "commands" / "daily-run.md").read_text(encoding="utf-8")
        for tool in safety.GMAIL_WRITE:
            self.assertNotIn(safety.GMAIL_PREFIX + tool, text)


if __name__ == "__main__":
    unittest.main()
