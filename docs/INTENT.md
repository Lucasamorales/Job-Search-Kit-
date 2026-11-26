# Intent: Job Search Kit dashboard

## Problem

The kit's daily run leaves its results in files: per-job records (`documents/applications/<id>/pipeline.json`),
generated PDFs, run records (`runs/`), and an Excel tracker. Reviewing the day's drafts, opening the right
CV and letter, marking what was sent and seeing whether the last run worked means juggling Explorer,
Excel and a terminal. People who use the kit need one simple local page that shows all of it and lets
them act on it.

## Done when

1. `python -m app` (or double-clicking `Open dashboard.bat`) starts a local web app on 127.0.0.1 and opens it.
2. **Overview** shows how many applications are waiting, sent and in interview, the last runs with their
   status, and any setup problems, with clear empty and error states.
3. **To Apply** lists every waiting draft, best score first, with links to the posting, CV, cover letter,
   form answers and outreach drafts, what to do, and the contacts found.
4. Marking a draft **Applied** or **Skip** from To Apply updates its record and the framework tracker CSV
   (same rules as `pipeline.py mark`), and it leaves the To Apply list.
5. **Applications** lists every job with its status; changing a status there is saved.
6. **Job detail** shows one job's blockers, gaps, contacts and outreach text, and links its files.
7. Files are served only from the kit's output folders; any other path is refused.
8. **Runs** lists run records and shows a run's log; **Settings** shows the current settings or explains
   what is wrong with them; **Update spreadsheet** runs the tracker sync and reports the result,
   including "the spreadsheet is open".
9. `/health` answers for monitoring and for the smoke test.
10. `python scripts/verify.py` passes and `python scripts/drive.py` saves screenshots to `artifacts/`.

## Out of scope

- Starting or scheduling a daily run from the page (that stays in the scripts and Claude).
- Editing settings from the page (read-only view; `/preferences` edits them).
- Sending, submitting or drafting anything to anyone (the kit never does).
- Accounts, multiple users, remote access, deployment.

## Stakes tier

low (demo).

## Stretch techniques opted in

- **Contract checks**: every `pipeline.json`, run record and form input is validated with pydantic at the boundary.
- **Property-based tests**: invariants of the duplicate-detection core (`jobkit.textnorm`) with Hypothesis.
- **Threat note** (below), with tests for the top three answers.
- **Exploration pass**: drive the app like a user after the features are done and report anything odd.

## Threat note: how could this be abused?

The app runs on the user's own computer and reads personal files.

1. **Another website in the browser posts to the local app** (cross-site request forgery) to mark jobs or
   trigger a sync. Answer: every state-changing request must come from the app's own origin (Origin or
   Referer check), otherwise 403.
2. **Path traversal through the file links** (`/files/../../.ssh/id_rsa`) to read any file on the disk.
   Answer: files are served only when the resolved path is inside an allowed output folder and has an
   allowed extension.
3. **DNS rebinding or exposure to the network**: a page on another domain resolving to 127.0.0.1, or the
   server listening on all interfaces. Answer: bind to 127.0.0.1 by default, and reject requests whose
   Host header is not localhost.

Also: scraped text (company names, posting snippets) is rendered with auto-escaping, never as HTML.
