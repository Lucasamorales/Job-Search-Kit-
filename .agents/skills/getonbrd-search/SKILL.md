---
name: getonbrd-search
version: 1.0.0
description: >
  Use this skill to search live tech job listings on Get on Board (getonbrd.com),
  the main tech job board for Latin America (Chile, Argentina, Mexico, Colombia,
  Peru, Uruguay, ...), including fully remote roles and roles open to remote
  workers in a given LATAM country, or to read one Get on Board posting in full.
  Scope: software, data, AI/ML, DevOps, QA, design and other tech roles. Trigger
  phrases: find tech jobs in Latin America, LATAM remote developer jobs, remote
  jobs from Argentina, Get on Board jobs, getonbrd, "are there any <role> jobs on
  Get on Board"; Spanish: buscar trabajo en tecnología, empleos remotos en
  Latinoamérica, ofertas de trabajo para programadores, búsqueda laboral tech,
  trabajo remoto desde Argentina, vacantes Get on Board.
context: fork
enabled: false  # Latin America portal - /setup turns it on when your market is in Latin America (or set true here yourself)
allowed-tools: Bash(bun run .agents/skills/getonbrd-search/cli/src/cli.ts *)
---

# Get on Board Search Skill

Search live job listings on **[Get on Board](https://www.getonbrd.com)**, the tech
recruitment platform for Latin America, through its documented **public JSON API**
(no login, no API key). **Zero runtime dependencies** - it runs with just `bun`.

## ⚠️ Personal use, low volume

The public API is documented as "open to anyone", and `robots.txt` allows
`User-agent: *`; it blocks only named AI crawlers (ClaudeBot, GPTBot, CCBot, ...)
and carries a Cloudflare `Content-Signal: search=yes, ai-train=no, use=reference`.
This CLI is a personal job-search tool that identifies itself honestly
(`Mozilla/5.0 (compatible; getonbrd-cli/1.0)`), not a crawler: **keep volume low,
never bulk-download the board, and never use the data to train models** (the
site's terms forbid "automatic downloading of all or part" of its content for
its customers and model training). Run it on your own responsibility.

## When to use this skill

- Find LATAM tech roles by keyword, optionally fully remote (`--remote`) or open
  to people living in one country (`--country ar`)
- Read a Get on Board posting in full (requirements, conditions, salary when posted)

## Commands

### Search job listings

```bash
bun run .agents/skills/getonbrd-search/cli/src/cli.ts search -q "<keywords>" [flags]
```

Query syntax: quotes do not narrow the match (bare `full stack`, double-quoted and single-quoted all returned 164; reversed inside double quotes, `"stack full"`, returned 161); adding a word narrows (`full` 935, `stack` 236, `full stack` 164); `OR` is not a union (`full OR stack` returned 32, fewer than either word alone). Pass multi-word terms bare.

Key flags (at least one of `--query`, `--remote`, `--country` is required - the API
rejects an unfiltered search):
- `--query <text>` / `-q <text>` - keywords: title, stack, skill.
- `--remote` - only **fully remote** jobs (work from anywhere). The value is optional:
  `--remote` and `--remote remote` are the same; any other value exits with `BAD_ARG`.
- `--country <code>` - ISO alpha-2 (`ar`, `cl`, `mx`, `co`, `pe`, `uy`, ...): jobs open to
  people in that country, **including remote-from-that-country jobs**
  (`remoteModality: remote_local`). For "remote from Argentina" use `--country ar`;
  `--remote` alone misses jobs restricted to LATAM residents.
  Cannot be combined with `--remote` (the API returns 422) - run two searches.
- `--jobage <days>` - posted within N days. **Client-side**: the API has no date
  parameter, so this filters only the fetched page. Results are roughly but not
  strictly date-ordered, so a recent posting can sit on a later page; when
  `meta.totalPages` > 1 and recency matters, check the next pages too.
- `--page <n>` - 1-indexed API page, 50 results per page.
- `--limit <n>` / `-n <n>` - cap results emitted (client-side).
- `--with-description` - add each posting's full text to JSON results (same request,
  no extra calls). Use it instead of looping `detail` over search hits.
- `--format json|table|plain` - default `json`.

There is no `--location` free-text flag: geography is `--country` (or put a city in
`--query`, which only matches text in the posting).

### Fetch full job detail

```bash
bun run .agents/skills/getonbrd-search/cli/src/cli.ts detail <id|url> [--format json|plain]
```

`id` is the slug from a search result (e.g. `senior-ai-full-stack-engineer-common-forge-ventures-remote`);
a `https://www.getonbrd.com/jobs/...` URL also works. A URL on any other host is
rejected with `BAD_ID`. Detail costs **two requests** (the API's single-job endpoint
needs a company key, so the CLI reads the public job page to learn the company, then
finds the job in that company's public job list); prefer `search --with-description`
when you already have the hits.

## Usage examples

```bash
# Python roles open to people in Argentina (incl. remote-from-AR), table view
bun run .agents/skills/getonbrd-search/cli/src/cli.ts search -q "python" --country ar --format table

# Fully remote AI engineer roles posted in the last 14 days
bun run .agents/skills/getonbrd-search/cli/src/cli.ts search -q "ai engineer" --remote --jobage 14 --format table

# Full stack roles open to Argentina, with full descriptions for screening
bun run .agents/skills/getonbrd-search/cli/src/cli.ts search -q "full stack" --country ar --limit 10 --with-description

# React roles in Mexico (second page)
bun run .agents/skills/getonbrd-search/cli/src/cli.ts search -q "react" --country mx --page 2 --format table

# Read one posting
bun run .agents/skills/getonbrd-search/cli/src/cli.ts detail senior-ai-full-stack-engineer-common-forge-ventures-remote --format plain
```

## Output formats

| Format | Best for |
|--------|----------|
| `json` | Default - programmatic use (`/scrape`); only format that carries `--with-description` text |
| `table` | Quick scanning; the id (slug) is the last, untruncated column |
| `plain` | Reading one posting (`detail`) |

Search JSON: `{ "meta": { "count", "page", "totalPages", "perPage" }, "results": [...] }`.
Each result has `id`, `title`, `company`, `location`, `date` (YYYY-MM-DD), `url`, plus
`remoteModality` (`fully_remote` | `remote_local` | `hybrid` | on-site value),
`seniority`, `modality` (Full time, ...), `category`, `salaryMin`/`salaryMax` (gross
USD per month, reference only; `null` when not posted). Missing values are `null`.
Errors go to **stderr** as `{ "error": "...", "code": "..." }` with exit code `1`.

## Notes

- `location` is built from the API: cities (`Santiago, Chile`), plus `Remote (anywhere)`
  for fully remote, or `Remote (<countries/regions>)` for remote-local jobs.
- The API reports `total_pages`, not a match count; `meta.totalPages` is at 50 per page.
- `detail` reports `source: "api"` normally, or `source: "page"` when the job is no
  longer in the company's public list (closed postings) and the page markup was parsed
  instead; the page path drops the site's off-screen "Apply only from getonbrd.com" /
  "GETONBRD Job ID" watermark lines.
- Search also matches description text, so top hits can be off-title (a `full stack`
  search returned a media-manager role); screen titles before reading.
- Postings are mostly in Spanish (some English/Portuguese); query in the language the
  posting would use (`desarrollador`, `ingeniero de datos`) as well as in English.
- Backoff with jitter on 429/5xx (max 6 retries); a 404 is `NOT_FOUND`.
