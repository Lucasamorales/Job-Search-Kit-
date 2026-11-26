# Feature map

How to reach each user-visible feature, and how it is checked. Paths are dashboard routes
(`python -m app`, or `python -m app --demo` for made-up sample data).

| Feature | Path to follow | Code | Tests | Screenshot (scripts/drive.py) |
|---|---|---|---|---|
| App shell, health, errors | Open `/`; `/health` returns `{"status": "ok"}`; an unknown page shows the friendly 404 | `app/server.py`, `app/settings.py`, `app/logs.py` | `app/tests/test_foundation.py`, smoke `app/tests/test_smoke.py` | `artifacts/home.png` |
| Overview | Open `/`: counts by status, best waiting matches, recent runs, "Things to fix" when the profile or settings need attention, empty state with no applications | `app/routes.py` (`overview`), `app/data.py`, `app/templates/overview.html` | `app/tests/test_to_apply.py` (overview tests) | `artifacts/home.png` |
| To Apply + marking | Open `/to-apply`, press **Applied** or **Skip** on a row: the row leaves the list, a notice confirms it, the record and the framework CSV are updated | `app/routes.py` (`to_apply`, `mark`), `jobkit.store.mark_job`, `app/templates/to_apply.html` | `app/tests/test_to_apply.py`, smoke `app/tests/test_smoke.py` | `artifacts/to-apply.png` |
| Applications + status | Open `/applications`: every job, interviews first; pick a status (waiting rows show "Choose…") and **Save** | `app/routes.py` (`applications`, `change_status`), `app/templates/applications.html` | `app/tests/test_applications.py`, smoke | `artifacts/applications.png` |
| Job detail | Click a job name: what to do, blockers, details, links, interview-prep gaps, contacts (guessed emails flagged), message drafts; **I applied** / **Skip this one** for waiting jobs | `app/routes.py` (`job_detail`), `app/templates/job.html` | `app/tests/test_applications.py`, smoke | `artifacts/jobs-initech-data-analyst.png` |
| File links | CV, cover letter, form answers open from `/files/...`; only `cv/`, `cover_letters/`, `documents/applications/`, and only .pdf/.txt/.md | `app/routes.py` (`serve_file`), `app/data.py` (`resolve_file`) | `app/tests/test_applications.py` (traversal and type tests) | – |
| Runs and logs | Open `/runs`: each run with its result, missed days and counts; **Open log** shows the run's full report (`/runs/<id>`) | `app/routes.py` (`runs`, `run_detail`), `app/data.py` (`recent_runs`, `run_log`) | `app/tests/test_runs_settings.py` | `artifacts/runs.png`, `artifacts/runs-2026-11-24-0930.png` |
| Settings (read-only) | Open `/settings`: the current settings in plain words, or what is wrong with the settings file | `app/routes.py` (`settings_page`), `app/templates/settings.html` | `app/tests/test_runs_settings.py` | `artifacts/settings.png` |
| Update spreadsheet | **Update spreadsheet** on Overview or Settings: reads marks made in the sheet, rebuilds it, reports changes, "spreadsheet is open" or a settings problem | `app/routes.py` (`sync_tracker`), `jobkit.tracker` | `app/tests/test_runs_settings.py`, smoke | – |
