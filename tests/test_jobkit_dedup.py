"""Labelled duplicate-detection cases, in both directions.

"must match": reposts of the same job under a reworded title. Missing one shows a repost
(with a heads-up), which is cheap. "must not match": different jobs at the same company.
Matching one HIDES a real job for good, which is the costly mistake.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from jobkit.textnorm import folder_name, norm_company, role_tokens, same_company, similar_role  # noqa: E402

MUST_MATCH = [
    ("Senior AI Engineer", "AI Engineer - Remote"),
    ("Sr. Full-Stack Engineer", "Full Stack Engineer (LATAM)"),
    ("Forward Deployed Engineer", "FDE"),
    ("Forward-Deployed Engineer (Remote)", "Senior Forward Deployed Engineer"),
    ("Machine Learning Engineer", "ML Engineer"),
    ("AI Engineer, Agents & LLMs", "AI Engineer (Agents, LLMs) - Contract"),
    ("Data Analyst", "Data Analyst (m/f/d)"),
    ("Desarrollador Full Stack", "Desarrollador Full-Stack Remoto"),
    ("Backend Engineer II", "Back-end Engineer"),
]
MUST_NOT_MATCH = [
    ("AI Engineer", "AI Platform Engineer"),
    ("Full Stack Engineer", "Full Stack Engineer, Payments"),
    ("Data Engineer", "Data Engineer (FDE)"),
    ("AI Engineer", "ML Engineer"),
    ("Backend Engineer", "Backend Engineering Manager"),
    ("Product Designer", "Product Manager"),
    ("Data Analyst", "Data Scientist"),
    ("Frontend Engineer", "Backend Engineer"),
]


class RoleSimilarity(unittest.TestCase):
    def test_reposts_match(self):
        for a, b in MUST_MATCH:
            with self.subTest(a=a, b=b):
                self.assertTrue(similar_role(a, b), f"{role_tokens(a)} vs {role_tokens(b)}")

    def test_different_jobs_do_not_match(self):
        for a, b in MUST_NOT_MATCH:
            with self.subTest(a=a, b=b):
                self.assertFalse(similar_role(a, b), f"{role_tokens(a)} vs {role_tokens(b)}")

    def test_fde_only_expands_as_a_whole_word(self):
        self.assertNotIn("forward", role_tokens("Fdesign Lead"))


class Companies(unittest.TestCase):
    def test_suffixes_and_accents(self):
        self.assertEqual(norm_company("Ørsted A/S"), norm_company("orsted"))
        self.assertTrue(same_company("Acme, Inc.", "ACME"))

    def test_whole_word_prefix_needs_a_distinctive_name(self):
        self.assertTrue(same_company("Fullstack", "Fullstack Labs"))
        self.assertFalse(same_company("Nova", "Nova Credit"))
        self.assertFalse(same_company("Data", "Data Robotics"))

    def test_aliases(self):
        aliases = {"recruiter brand": "client co"}
        self.assertTrue(same_company("Recruiter Brand", "Client Co", aliases))


class FolderName(unittest.TestCase):
    def test_matches_documents_readme_rule(self):
        self.assertEqual(folder_name("Novo Nordisk A/S", "ML Engineer"), "novo_nordisk_as_ml_engineer")
        self.assertEqual(folder_name("  Café ", "Dev (Sr.)"), "cafe_dev_sr")
        with self.assertRaises(ValueError):
            folder_name("!!", "??")


if __name__ == "__main__":
    unittest.main()
