# Himalayas API Reference

Endpoints and response structure used by `himalayas-search`, from reconnaissance on
2026-11-10. Official docs: <https://himalayas.app/api>; OpenAPI 3.1 spec:
<https://himalayas.app/docs/openapi.json>. Terms: <https://himalayas.app/terms#api>.

## Access

- Public JSON, no authentication. An optional free API key (`Authorization: Bearer`)
  raises limits to 60 req/min and 10,000/day per account; without a key, callers
  share one public allowance. This CLI sends no key.
- `robots.txt` (`User-agent: *`): `Allow: /`, disallows `/apply` and paginated listing
  pages (`/jobs?page=`, `/jobs*&page=`, `/companies?page=` …). The `/jobs/api/...`
  endpoints are not disallowed. The CLI never fetches HTML listing pages.
- API terms: apply via `applicationLink` unchanged; credit Himalayas visibly; do not
  pass the jobs on to other job boards, aggregators, Google Jobs or LinkedIn Jobs.
- User-Agent sent: `Mozilla/5.0 (compatible; himalayas-cli/1.0)` — accepted (200).

## Endpoints

| Endpoint | Use | Used by CLI |
|----------|-----|-------------|
| `GET /jobs/api/search` | Filtered search, 20 per page, `page` pagination | `search` |
| `GET /jobs/api/companies/{company}/jobs/{slug}` | One job by its guid path | `detail` |
| `GET /jobs/api` | Full browse feed, `limit` ≤ 20, `cursor` pagination (`nextCursor` → `?cursor=`; `offset` deprecated) | not used (cannot honour `--page`/`--query`) |

### Search parameters (`/jobs/api/search`)

| Param | Values | CLI flag |
|-------|--------|----------|
| `q` | free text | `--query` / `-q` |
| `country` | ISO alpha-2, country name, slug or abbreviation. Includes worldwide roles open to that country. Regions (`LATAM`) → `400 {"ok":false,"errors":"Invalid country"}` | `--country` / `-c` |
| `worldwide` | `true` = only worldwide-friendly jobs | not exposed |
| `exclude_worldwide` | `true` = with `country`, drop worldwide matches | not exposed |
| `seniority` | `Entry-level`, `Mid-level`, `Senior`, `Manager`, `Director`, `Executive` | not exposed |
| `employment_type` | `Full Time`, `Part Time`, `Contractor`, `Temporary`, `Intern`, `Volunteer`, `Other` | not exposed |
| `company` | company slug(s), comma-separated | not exposed |
| `timezone` | `-5`, `UTC-5`, `UTC+05:30` | not exposed |
| `sort` | `relevant` (default), `recent`, `salaryAsc`, `salaryDesc`, `nameAToZ`, `nameZToA`, `jobs` | `--sort` (first four) |
| `page` | 1-based | `--page` |

No posting-age parameter exists: `--jobage` filters the returned page on `pubDate`
and sets `sort=recent` unless `--sort` was given.

Observed totals (2026-11-10): `q=full stack` 4085; with `country=AR` 308;
`country=AR&exclude_worldwide=true` 279; `worldwide=true` 29.

### Query syntax test (Step 4)

| `q` | `totalCount` |
|-----|-------------|
| `full stack` | 4085 |
| `"full stack"` | 4085 |
| `'full stack'` | 4085 |
| `"stack full"` | 4085 |
| `react` / `django` | 4217 / 456 |
| `react OR django` | 1 |

Quotes and word order change nothing; `OR` is a literal word, not an operator.
Totals for broad queries appear capped at 5000.

## Response structure

Search envelope:

```json
{ "comments": "...", "updatedAt": 1794315610, "offset": 0, "limit": 20,
  "totalCount": 308, "jobs": [ Job, ... ] }
```

`comments` is API-maintainer prose (changelog notes); the CLI ignores it.
`totalCount` is an estimate (up to a day old, can run high) — the docs say to page
until a page returns no jobs rather than trusting it.

`Job` fields:

| Field | Type | CLI output |
|-------|------|------------|
| `title` | string | `title` |
| `excerpt` | string (plain text) | `excerpt` |
| `companyName` / `companySlug` / `companyLogo` | string | `company` (name) |
| `employmentType` | string | `employmentType` |
| `minSalary` / `maxSalary` | number \| null | `salary` (`"USD 1150–1220/monthly"`) |
| `salaryPeriod` / `currency` | string | part of `salary` |
| `seniority` | string[] | `seniority` |
| `locationRestrictions` | string[] (country names; empty = no country restriction) | `locationRestrictions`, `location` label |
| `timezoneRestrictions` | number[] (UTC offsets; unrestricted jobs list every offset) | `detail` only |
| `categories` / `parentCategories` | string[] | `detail` `categories` |
| `description` | sanitized HTML | `detail` `description` (visible text) |
| `pubDate` / `expiryDate` | unix seconds | `date` / `expiryDate` (`YYYY-MM-DD`) |
| `applicationLink` | URL (`…?utm_source=api`) | `applyUrl` |
| `guid` | `https://himalayas.app/companies/{company}/jobs/{slug}` | `id` = `{company}/{slug}`, `url` |

A job is open to a country when `locationRestrictions` is empty or includes it
**and** `timezoneRestrictions` includes one of the country's standard UTC offsets
(Himalayas docs). `--country` applies this server-side.

### Per-job endpoint statuses

| Status | Meaning | CLI |
|--------|---------|-----|
| 200 | `{ "job": Job }` — open | prints detail |
| 404 | `{"ok":false,"errors":"Job not found."}` | `NOT_FOUND`, exit 1 |
| 410 | `{"ok":false,"errors":…,"expired":true,"expiryDate":<unix>}` — closed | `JOB_CLOSED`, exit 1 |
| 429 / 503 | rate limited / temporarily unavailable | retried with backoff |

## Job page URL

```
https://himalayas.app/companies/{company}/jobs/{slug}
```

`detail` accepts that URL (or the `/jobs/api/companies/...` form) and maps it to the
per-job API endpoint; it never fetches the HTML page.
