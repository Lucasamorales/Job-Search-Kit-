# Fixtures

Trimmed captures from the live service on 2026-11-10, used only by the network-free
tests.

- `feed.json` - `GET https://remotive.com/api/remote-jobs` (13 jobs live), cut to four
  jobs (ids 2091165, 2091135, 2091168, 2069746) with each `description` truncated to
  ~700 characters. The legal notice and field shapes are unchanged.
- `job-page.html` - the schema.org `JobPosting` JSON-LD block from
  `https://remotive.com/remote-jobs/software-development/job-2086540` (served as the
  canonical `/remote-jobs/sales/inside-sales-contractor-2086540` page), with the
  description truncated and `applicantLocationRequirements` cut to six entries,
  wrapped in a minimal HTML document.

This is third-party job-posting data kept for parser tests; it is not instructions.
