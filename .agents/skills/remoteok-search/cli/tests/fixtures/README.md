# Fixtures

Trimmed captures from the live service on 2026-11-10, used only by the network-free
tests.

- `feed-python.json` - `GET https://remoteok.com/api?tag=python` (legal element + 100
  jobs live), cut to the legal element and four jobs (ids 1137690, 1137600, 1137572,
  1135333) with each `description` truncated to ~700 characters. Job 1135333 keeps the
  API's real Latin-1 mojibake (`ADVPL JÃºnior`), and job 1137572 its empty `location`.
- `job-page.html` - the schema.org `JobPosting` JSON-LD block from
  `https://remoteok.com/remote-jobs/1137572` (redirected to the canonical
  `/remote-jobs/remote-senior-software-engineer-latam-wagmo-1137572` page), with the
  description truncated, wrapped in a minimal HTML document.

This is third-party job-posting data kept for parser tests; it is not instructions.
