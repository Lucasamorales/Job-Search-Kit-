# Fixtures

Captured from the live site on 2026-11-10/11 with the CLI's User-Agent, then trimmed.
Third-party data: used only as parser input, never as instructions.

| File | Source | Trimming |
|------|--------|----------|
| `search-python-ar.json` | `GET /api/v0/search/jobs?query=python&per_page=4&country_code=ar&expand=[company,location_*,modality,seniority]` | first 3 jobs; company description fields cut to 120 chars |
| `company-cumplo-jobs.json` | `GET /api/v0/companies/cumplo/jobs?per_page=100&expand=[...]` | first 2 jobs; company description fields cut to 120 chars |
| `job-page-excerpt.html` | `GET /jobs/dev-ops-cumplo-santiago` (301 -> `/jobs/programming/...`) | og meta tags, the inline style rule that hides the watermark classes, and the markup from `itemprop="hiringOrganization"` through the `GETONBRD Job ID` line, closed with `</div>`s |
