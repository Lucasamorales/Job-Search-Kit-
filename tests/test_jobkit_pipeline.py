"""End-to-end tests of tools/pipeline.py on a throwaway folder (JOBKIT_ROOT)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PIPELINE = REPO / "tools" / "pipeline.py"

CSV_HEADER = (
    "date,company,sector,role,role_type,channel,status,contact_person,fit_rating,notes,"
    "cv_file,cover_letter_file,source,deadline"
)


def job(company, role, score, **extra):
    d = {
        "company": company,
        "role": role,
        "score": score,
        "posting_url": "https://jobs.lever.co/x/1",
        "apply_url": "https://jobs.lever.co/x/1",
        "apply_via": "Lever",
        "needs_account": False,
        "blockers": [],
        "todo": "",
        "contacts": [
            {"name": "Pat Doe", "title": "Recruiter", "email": "pat@x.example", "email_guessed": True}
        ],
        "gaps": [],
        "drafted": "2026-11-20",
        "status": "drafted",
        "applied_on": None,
    }
    d.update(extra)
    return d


class PipelineCli(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="jobkit-"))
        (self.root / "config").mkdir()
        shutil.copy(REPO / "config" / "config.example.yaml", self.root / "config" / "config.example.yaml")
        (self.root / "profile").mkdir()
        self.xlsx = self.root / "out" / "Tracker.xlsx"
        (self.root / "profile" / "config.yaml").write_text(
            "version: 1\nrun:\n  mode: draft\ntracker:\n  backend: excel\n  path: '"
            + self.xlsx.as_posix()
            + "'\n",
            encoding="utf-8",
        )
        (self.root / "job_search_tracker.csv").write_text(
            CSV_HEADER + "\r\n"
            "2026-11-01,Globex,,Data Analyst,,,applied,,70,,,,,\r\n"
            "2026-11-20,Initech,,Backend Engineer,,,drafted,,80,,,,,\r\n"
            "2026-11-20,Umbrella,,Data Engineer,,,drafted,,65,,,,,\r\n",
            encoding="utf-8",
            newline="",
        )
        apps = self.root / "documents" / "applications"
        for folder, data in {
            "initech_backend_engineer": job("Initech", "Backend Engineer", 80),
            "globex_data_analyst_mfd": job("Globex", "Data Analyst (m/f/d)", 72),  # repost of a sent job
            "umbrella_data_engineer": job("Umbrella", "Data Engineer", 65),
            "evil_co_role": job('=HYPERLINK("http://x.example","click")', "Analyst", 61),
        }.items():
            (apps / folder).mkdir(parents=True)
            (apps / folder / "pipeline.json").write_text(json.dumps(data), encoding="utf-8")
        self.env = {**os.environ, "JOBKIT_ROOT": str(self.root), "PYTHONDONTWRITEBYTECODE": "1"}
        self.env.pop("JOBKIT_CONFIG", None)
        self.env.pop("JOBKIT_TRACKER", None)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def run_cli(self, *args, expect=0):
        p = subprocess.run(
            [sys.executable, str(PIPELINE), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=self.env,
        )
        self.assertEqual(expect, p.returncode, p.stderr + p.stdout)
        return json.loads(p.stdout) if p.stdout.strip() else None

    def load(self, folder):
        return json.loads(
            (self.root / "documents" / "applications" / folder / "pipeline.json").read_text(encoding="utf-8")
        )

    def test_config_problems_are_reported_plainly(self):
        (self.root / "profile" / "config.yaml").write_text(
            "version: 1\nfilters:\n  min_score: 140\n", encoding="utf-8"
        )
        p = subprocess.run(
            [sys.executable, str(PIPELINE), "config", "check"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=self.env,
        )
        self.assertEqual(2, p.returncode)
        self.assertIn("min_score", p.stderr)

    def test_missing_config_points_to_setup(self):
        (self.root / "profile" / "config.yaml").unlink()
        p = subprocess.run(
            [sys.executable, str(PIPELINE), "check", "--company", "A", "--role", "B"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=self.env,
        )
        self.assertEqual(2, p.returncode)
        self.assertIn("/setup", p.stderr)

    def test_sync_round_trip(self):
        import openpyxl

        res = self.run_cli("sync")
        self.assertTrue(res["created"])
        self.assertTrue(self.xlsx.exists())
        # the repost of an application already sent is dropped as a duplicate
        self.assertEqual("duplicate", self.load("globex_data_analyst_mfd")["status"])
        self.assertEqual(3, res["to_apply"])

        wb = openpyxl.load_workbook(self.xlsx)
        todo = wb["To Apply"]
        head = {c.value: c.column for c in todo[1]}
        ids = [todo.cell(r, head["ID"]).value for r in range(2, todo.max_row + 1)]
        self.assertEqual(["initech_backend_engineer", "umbrella_data_engineer", "evil_co_role"], ids)
        # scraped text that looks like a formula is stored as text
        evil = next(
            todo.cell(r, head["Company"])
            for r in range(2, todo.max_row + 1)
            if todo.cell(r, head["ID"]).value == "evil_co_role"
        )
        self.assertEqual("s", evil.data_type)
        self.assertIn("guessed, verify", todo.cell(2, head["Contacts"]).value)

        # She marks Initech applied, and adds a row by hand for a job she sent elsewhere.
        todo.cell(2, head["Mark"]).value = "Applied"
        apps = wb["Applications"]
        apps.insert_cols(3)  # moving columns by hand must not shift data
        apps.cell(1, 3).value = "My column"
        ah = {c.value: c.column for c in apps[1] if c.value}
        r = apps.max_row + 1
        apps.cell(r, ah["Company"]).value = "Hooli"
        apps.cell(r, ah["Role"]).value = "Product Analyst"
        apps.cell(r, ah["Status"]).value = "Applied"
        apps.cell(r, ah["Applied on"]).value = "2026-11-24"
        wb.save(self.xlsx)

        res = self.run_cli("sync")
        self.assertIn("Initech / Backend Engineer: drafted -> applied", res["changes"])
        self.assertEqual("applied", self.load("initech_backend_engineer")["status"])
        csv_text = (self.root / "job_search_tracker.csv").read_text(encoding="utf-8")
        self.assertIn("Initech,,Backend Engineer,,,applied", csv_text)

        wb = openpyxl.load_workbook(self.xlsx)
        apps = wb["Applications"]
        ah = {c.value: c.column for c in apps[1] if c.value}
        companies = [apps.cell(r, ah["Company"]).value for r in range(2, apps.max_row + 1)]
        self.assertIn("Hooli", companies)  # hand row kept
        self.assertEqual("My column", apps.cell(1, 3).value)
        initech = next(
            r
            for r in range(2, apps.max_row + 1)
            if apps.cell(r, ah["ID"]).value == "initech_backend_engineer"
        )
        self.assertEqual("Applied", apps.cell(initech, ah["Status"]).value)

        # the hand-added row now blocks drafting the same job again
        self.assertEqual(
            "skip",
            self.run_cli("check", "--company", "Hooli Inc", "--role", "Sr Product Analyst")["decision"],
        )
        # ...but a different role at that company is fine, with a heads-up, after the cooldown
        res = self.run_cli("check", "--company", "Hooli", "--role", "Data Scientist")
        self.assertIn(res["decision"], ("ok", "defer"))

        backups = list((self.root / "runs" / "backups").glob("Tracker-*.xlsx"))
        self.assertTrue(backups)

    def test_dry_run_changes_nothing(self):
        before = self.load("globex_data_analyst_mfd")
        res = self.run_cli("sync", "--dry-run")
        self.assertTrue(res.get("dry_run") or "would_create" in res)
        self.assertEqual(before, self.load("globex_data_analyst_mfd"))
        self.assertFalse(self.xlsx.exists())

    def test_mark_and_cooldown(self):
        self.run_cli("mark", "umbrella_data_engineer", "applied", "--date", "2099-01-01")
        self.assertEqual("applied", self.load("umbrella_data_engineer")["status"])
        res = self.run_cli("check", "--company", "Umbrella", "--role", "Security Engineer")
        self.assertIn(res["decision"], ("ok", "defer"))
        self.run_cli("mark", "nope", "applied", expect=1)

    def test_rejection_cooldown(self):
        self.run_cli("mark", "umbrella_data_engineer", "rejected")
        res = self.run_cli("check", "--company", "Umbrella Corp", "--role", "Security Engineer")
        self.assertEqual("skip", res["decision"])

    def test_run_log(self):
        info = self.run_cli("run", "start")
        self.assertIn("draft_budget", info)
        self.assertEqual(4, info["waiting"])  # all four are drafted until a sync runs
        rec = self.run_cli("run", "finish", "--status", "ok", "--summary", '{"drafted": 2}')
        self.assertEqual("ok", rec["status"])
        status = self.run_cli("status")
        self.assertEqual("ok", status["runs"][0]["status"])

    def test_candidates_filter_and_one_per_company(self):
        seen = {
            "seen": {
                "a": {
                    "status": "ranked",
                    "rank_score": 90,
                    "company": "Initech",
                    "title": "Backend Engineer",
                    "url": "u1",
                    "location_verdict": "PASS",
                    "language_gate": "PASS",
                },  # already drafted
                "b": {
                    "status": "ranked",
                    "rank_score": 85,
                    "company": "Hooli",
                    "title": "Analyst",
                    "url": "u2",
                    "location_verdict": "FAIL",
                    "language_gate": "PASS",
                },  # location veto
                "c": {
                    "status": "ranked",
                    "rank_score": 80,
                    "company": "Vandelay",
                    "title": "Data Analyst",
                    "url": "u3",
                    "location_verdict": "PASS",
                    "language_gate": "PASS",
                },
                "d": {
                    "status": "ranked",
                    "rank_score": 75,
                    "company": "Vandelay Industries",
                    "title": "BI Analyst",
                    "url": "u4",
                    "location_verdict": "FLAG",
                    "language_gate": "PASS",
                },  # same company this run
                "e": {
                    "status": "ranked",
                    "rank_score": 40,
                    "company": "Pied Piper",
                    "title": "Analyst",
                    "url": "u5",
                    "location_verdict": "PASS",
                    "language_gate": "PASS",
                },  # below min score
                "f": {"status": "skipped", "rank_score": 99, "company": "Acme", "title": "Analyst"},
            }
        }
        (self.root / "job_scraper").mkdir()
        (self.root / "job_scraper" / "seen_jobs.json").write_text(json.dumps(seen), encoding="utf-8")
        res = self.run_cli("candidates", "--limit", "5")
        self.assertEqual(["c"], [c["key"] for c in res["candidates"]])
        self.assertIn("d", [d["key"] for d in res["deferred"]])
        self.assertIn("a", [s["key"] for s in res["skipped"]])

    def test_route_and_alias(self):
        self.assertTrue(
            self.run_cli("route", "--url", "https://acme.wd5.myworkdayjobs.com/x")["needs_account"]
        )
        self.assertFalse(self.run_cli("route", "--url", "https://jobs.ashbyhq.com/acme/1")["needs_account"])
        self.run_cli("alias", "add", "Talent Brand", "Initech")
        self.assertEqual(
            "skip",
            self.run_cli("check", "--company", "Talent Brand", "--role", "Backend Engineer")["decision"],
        )


if __name__ == "__main__":
    unittest.main()


class JobIds(unittest.TestCase):
    def test_find_job_only_accepts_plain_folder_names(self):
        sys.path.insert(0, str(REPO / "tools"))
        from jobkit import store

        root = Path(tempfile.mkdtemp(prefix="jobkit-ids-"))
        record = json.dumps({"company": "Planted", "role": "Record"})
        for planted in ("documents/pipeline.json", "documents/x/pipeline.json", "pipeline.json"):
            (root / planted).parent.mkdir(parents=True, exist_ok=True)
            (root / planted).write_text(record, encoding="utf-8")
        (root / "documents" / "applications" / "real_job").mkdir(parents=True)
        (root / "documents" / "applications" / "real_job" / "pipeline.json").write_text(
            record, encoding="utf-8"
        )
        old = os.environ.get("JOBKIT_ROOT")
        os.environ["JOBKIT_ROOT"] = str(root)
        try:
            self.assertIsNotNone(store.find_job("real_job"))
            for bad in ("..", "../x", "..\\x", "../..", "..\\..", "a/b", "a\\b", "", "C:x"):
                with self.subTest(bad=bad):
                    self.assertIsNone(store.find_job(bad))
        finally:
            if old is None:
                os.environ.pop("JOBKIT_ROOT", None)
            else:
                os.environ["JOBKIT_ROOT"] = old
            shutil.rmtree(root, ignore_errors=True)
