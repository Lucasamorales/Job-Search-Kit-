# Get on Board reference

What this skill depends on. Update this file when the API or the job page changes.
Verified live on 2026-11-10/11.

## Access

- Public API docs: `https://www.getonbrd.com/api-doc.html` (Scalar UI over the spec at
  `/doc/openapi.yaml`). The spec describes a **Public API** ("Open to anyone ... No
  authentication required": categories, companies, published jobs, job search) and a
  **Private API** (company API key).
- `robots.txt`: `User-agent: *` / `Allow: /` with `Content-Signal: search=yes,ai-train=no,use=reference`;
  named AI crawlers (ClaudeBot, anthropic-ai, Claude-Web, GPTBot, CCBot, ...) are disallowed.
  `Claude-User` is not named.
- Terms (`/about/tos`) are a customer (company) agreement; relevant clauses: no
  "automatic downloading of all or part" of GoB content, no use to train models, API
  throttling may apply. No public rate limit is documented; none was hit.
- The CLI sends `User-Agent: Mozilla/5.0 (compatible; getonbrd-cli/1.0)`.

| Endpoint | Auth | Used by |
|----------|------|---------|
| `GET /api/v0/search/jobs` | none | `search` |
| `GET /api/v0/companies/{company_id}/jobs` | none | `detail` |
| `GET /jobs/{slug}` (HTML, 301 -> `/jobs/{category}/{slug}`) | none | `detail` (company lookup + fallback) |
| `GET /api/v0/jobs/{slug}` | **401 without a company key** | not used |

## `GET /api/v0/search/jobs`

| Param | CLI flag | Notes |
|-------|----------|-------|
| `query` | `--query` / `-q` | Free text. Quotes do not narrow; extra words narrow; `OR` is not a union (totals in SKILL.md). Matches description text too, so top hits can be off-title. |
| `remote` | `--remote [remote]` | `true` -> only `remote_modality: fully_remote`. `remote=false` is no filter. |
| `country_code` | `--country` | ISO alpha-2, lowercase. Returns jobs located in the country **and** `remote_local` jobs open to it. |
| `page` | `--page` | 1-indexed. Past the end: `data: []`. |
| `per_page` | (fixed 50) | Max 120. With `per_page=1`, `meta.total_pages` equals the exact match count (used for the query-syntax totals). |
| `expand` | (fixed) | JSON array string: `["company","location_cities","location_regions","location_tenants","modality","seniority"]`. |
| `companies`, `featured`, `board_host`, `lang` | - | Not exposed. |

- At least one of `query`, `companies`, `featured`, `remote`, `country_code`, `board_host`
  is required: otherwise **422** `{"message":"One of query, ... parameters is required"}`.
- `country_code` + `remote` together: **422** "Localization conflict ... make two requests".
- No date filter exists, so `--jobage` filters client-side on the fetched page. Results
  are roughly but **not strictly** date-ordered (observed: 11-03, 11-03, 10-31, 11-03,
  10-12 for one query), so recent postings can appear on later pages.

Response: `{ "data": [job...], "meta": { "page", "per_page", "total_pages" } }`.

### Job object (fields read)

```jsonc
{
  "id": "senior-ai-full-stack-engineer-common-forge-ventures-remote", // slug -> result.id
  "type": "job",
  "attributes": {
    "title": "Senior AI / Full-Stack Engineer",
    "projects": "<p>...</p>",            // intro section (HTML)
    "functions_headline": "What you'll do", "functions": "<ul>...</ul>",
    "description_headline": "Core requirements", "description": "<ul>...</ul>",
    "desirable_headline": "Nice to have", "desirable": "<ul>...</ul>",
    "benefits_headline": "Compensation and benefits", "benefits": "<ul>...</ul>",
    "remote": true,
    "remote_modality": "remote_local",   // fully_remote | remote_local | hybrid | (on-site)
    "countries": ["Remote"],             // or ["Chile"] for located jobs
    "category_name": "Machine Learning & AI",
    "perks": ["flexible_hours", ...],
    "min_salary": 3000, "max_salary": 5000, // gross USD/month (page: "Gross salary $3000 - 5000 USD/month")
    "published_at": 1794336455,          // epoch seconds -> result.date (YYYY-MM-DD, UTC)
    "company": { "data": { "id": "common-forge-ventures", "attributes": { "name": "Common Forge Ventures", ... } } },
    "location_cities":  { "data": [{ "attributes": { "name": "Santiago", "country": "Chile" } }] },
    "location_regions": { "data": [{ "id": "south_america", "attributes": { "name": "South America" } }] },
    "location_tenants": { "data": [{ "id": "argentina", "attributes": { "name": "Argentina" } }] },
    "modality":  { "data": { "attributes": { "name": "Full time" } } },
    "seniority": { "data": { "attributes": { "name": "Senior" } } }
  },
  "links": { "public_url": "https://www.getonbrd.com/jobs/<slug>" }  // -> result.url
}
```

## `GET /api/v0/companies/{company_id}/jobs`

Same job objects and `meta`; accepts `per_page` (detail uses 100), `page`, `expand`.
`detail` pages through at most 3 pages looking for `id === slug`.

## Job page (`/jobs/{slug}`)

Server-rendered (Rails). Anchors used:

- Company: first `href="/companies/<id>"` inside `itemprop="hiringOrganization"`
  (skip `/companies/signup`); name in `<strong itemprop="name">`.
- Title: `<span itemprop="title">`. Date: `<time datetime="..." itemprop="datePosted">`.
- Location: `<meta content=".." itemprop="addressLocality">` / `addressCountry`.
- Body: `<div id="job-body" itemprop="description">` (nested divs: intro, `<h3>` section
  headings, `gb-rich-txt` blocks, then perks boxes).
- Canonical: `<meta property="og:url">`.
- **Watermarks:** the body contains `<p class="<random>">Apply only from getonbrd.com.</p>`
  and `<p class="<random>">GETONBRD Job ID: NNNNN</p>`, hidden by an inline `<style>`
  rule `.<a>, .<b> { position: fixed; top: 100%; }` with per-request class names.
  `hiddenClasses()` reads inline styles for such rules (plus the site's `hide` /
  `fake-hidden` utility classes) and marks those elements `hidden` before `visibleHtml`.
