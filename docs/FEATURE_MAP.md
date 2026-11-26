# Feature map

How to reach each user-visible feature, and how it is checked. Paths are dashboard routes
(`python -m app`, or `python -m app --demo` for made-up sample data).

| Feature | Path to follow | Code | Tests | Screenshot (scripts/drive.py) |
|---|---|---|---|---|
| App shell, health, errors | Open `/`; `/health` returns `{"status": "ok"}`; an unknown page shows the friendly 404 | `app/server.py`, `app/settings.py`, `app/logs.py` | `app/tests/test_foundation.py`, smoke `app/tests/test_smoke.py` | `artifacts/home.png` |
| Overview | Open `/`: counts by status, best waiting matches, recent runs, "Things to fix" when the profile or settings need attention, empty state with no applications | `app/routes.py` (`overview`), `app/data.py`, `app/templates/overview.html` | `app/tests/test_to_apply.py` (overview tests) | `artifacts/home.png` |
| To Apply + marking | Open `/to-apply`, press **Applied** or **Skip** on a row: the row leaves the list, a notice confirms it, the record and the framework CSV are updated | `app/routes.py` (`to_apply`, `mark`), `jobkit.store.mark_job`, `app/templates/to_apply.html` | `app/tests/test_to_apply.py`, smoke `app/tests/test_smoke.py` | `artifacts/to-apply.png` |
