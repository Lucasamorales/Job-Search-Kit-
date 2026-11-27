"""Guards for the onboarding privacy warning (issue #345 in the original framework).

/setup writes personal data into tracked files, so it must check where the working copy would publish
to, and warn about a public remote, BEFORE it writes anything, not in its closing notes.
"""
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SETUP_COMMAND = REPO / ".claude" / "commands" / "setup.md"


class TestSetupChecksOriginBeforeWriting(unittest.TestCase):
    def test_preflight_exists_and_precedes_profile_generation(self):
        text = SETUP_COMMAND.read_text(encoding="utf-8")
        self.assertIn(
            "git remote get-url origin",
            text,
            "/setup must check where the working copy would publish to",
        )
        preflight_at = text.index("git remote get-url origin")
        writes_at = text.index("## Step 3: Generate Profile Files")
        self.assertLess(
            preflight_at,
            writes_at,
            "the origin check must run before any profile file is written - the "
            "existing Step 4 note fires after everything is already on disk",
        )
        self.assertIn(
            "public",
            text[max(0, preflight_at - 2000) : preflight_at + 2000].lower(),
            "the preflight must be about public visibility, not just remote presence",
        )

    def test_privacy_advice_points_at_the_readme(self):
        text = SETUP_COMMAND.read_text(encoding="utf-8")
        self.assertNotIn("SETUP.md", text, "the framework's SETUP.md is not part of the kit")
        self.assertIn('"Safety and privacy"', text)


if __name__ == "__main__":
    unittest.main()
