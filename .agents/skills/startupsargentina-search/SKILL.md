---
name: startupsargentina-search
version: 1.0.0
description: >
  Use this skill to search live job postings at Argentine startups and tech
  companies on Startups Argentina (startupsargentina.com, "Directorio y trabajos
  en el ecosistema startup"), browse its listing by area (engineering, data/AI,
  product, ...) and work mode (remoto, híbrido, presencial), or read one posting
  in full. Market: Argentina (roles hiring from Argentina, many remote/LATAM).
  Trigger phrases: startup jobs in Argentina, Argentine startup vacancies, jobs at
  Argentinian startups, Startups Argentina jobs; Spanish: empleos, trabajos en
  startups argentinas, vacantes en startups, búsqueda laboral, buscar trabajo en
  Argentina, ofertas de empleo en startups, trabajo remoto en startups,
  "¿hay vacantes de <rol> en startups argentinas?".
context: fork
enabled: false  # Latin America portal - /setup turns it on when your market is in Latin America (or set true here yourself)
allowed-tools: Bash(bun run .agents/skills/startupsargentina-search/cli/src/cli.ts *)
---

# Startups Argentina Search Skill

Search job postings on **[Startups Argentina](https://www.startupsargentina.com)**, a
directory and job board of startups that hire from Argentina (Mercado Libre, Clara,
Sezzle, Despegar, Wallbit, ...). It reads the site's **public, server-rendered pages**
- no login, no API key - with **zero runtime dependencies** (just `bun`).

## ⚠️ Personal use, low volume

`robots.txt` allows `User-agent: *` on the job pages but **disallows `/api/`** for every
agent, so this CLI never calls the site's JSON endpoints (`/api/jobs/keyword-search`,
`/api/mcp`, ...) even though the browser UI does - it fetches only the HTML pages a
visitor loads. The site's Content-Signal is `search=yes, ai-input=yes, ai-train=no`;
its terms (`/terminos`) contain no clause on automated access. It identifies itself
honestly (`Mozilla/5.0 (compatible; startupsargentina-cli/1.0)`). Keep volume low -
a few searches per session, not a crawl. Run it on your own responsibility.

The site also offers an official MCP connector (`/mcp`, sign-in required) for saving
jobs and tracking applications; this skill is read-only search + detail and does not
use it.

## When to use this skill

- Keyword search across Argentine startup postings (role, stack, seniority, company)
- Browse the newest postings by area and work mode, page by page
- Read one posting in full, with the employer's own apply link

## Commands

### Search job listings

```bash
# keyword search (one page, up to 60 hits)
bun run .agents/skills/startupsargentina-search/cli/src/cli.ts search -q "<keywords>" [--jobage N] [--limit N] [--format json|table|plain]
# browse listing (no keywords), filterable and paginated
bun run .agents/skills/startupsargentina-search/cli/src/cli.ts search [--area <area>] [--remote <mode>] [--page N] [flags]
```

Query syntax: never quote - a double- or single-quoted query (`"full stack"`, `'full stack'`, `"stack full"`) returned 0 results against 45 for bare `full stack`; adding a word narrows (`full` 194, `stack` 50, `full stack` 45); `OR` is not a union (`full OR stack` returned the same 45 as `full stack`). Short terms match broadly (`ai engineer` returned 182, almost all of `engineer`'s 194), so prefer specific terms (`python`, `machine learning`, `react`).

Key flags:
- `--query <text>` / `-q <text>` - keywords. Uses the site's keyword page (`/jobs?q=`),
  which renders **at most 60 results on a single page**; `meta.total` is the count
  the site reports and `meta.truncated` says whether hits were cut off. Narrow the
  query rather than paging - with `--query`, `--page 2+` is always empty.
- `--area <area>` - browse only: `product`, `design`, `engineering`, `data` (Datos e IA),
  `sales`, `marketing`, `operations`, `customer`, `people`, `finance_legal`.
- `--remote <mode>` - browse only: `remoto`, `hibrido`, `presencial` (or `remote`,
  `hybrid`, `onsite`).
- `--page <n>` - browse listing page (24 rows per page, roughly newest first).
- `--jobage <days>` - posted within N days, **client-side**. Keyword results carry an
  exact day ("6 nov"); the browse listing only says "hace 3 semanas"/"hace 2 meses",
  so those dates are approximate (`dateApproximate: true`, the newest the posting
  could be).
- `--limit <n>` / `-n <n>` - cap results emitted (client-side).
- `--format json|table|plain` - default `json`.

`--area`/`--remote` cannot be combined with `--query` (the keyword page ignores them;
the CLI exits with `CONFLICTING_FILTERS` instead of returning unfiltered results).
There is no location parameter: put a city or "remoto" in `--query`, or browse with
`--remote remoto`.

### Fetch full job detail

```bash
bun run .agents/skills/startupsargentina-search/cli/src/cli.ts detail <id|url> [--format json|plain]
```

`id` is the UUID from a search result (e.g. `f0d5a302-5b45-494d-b96b-f3bc6c9acfc6`), or
pass a `https://www.startupsargentina.com/empleos/<company>/<uuid>/<slug>` URL. A URL on
any other host - including the employer apply link - is rejected with `BAD_ID`. Returns
the description, area, location, publish date, the site's fact list (Modalidad, Tipo,
...) and `applyUrl` (the employer's ATS link with `utm_*` removed - information for the
user; this CLI never fetches it).

## Usage examples

```bash
# Python roles at Argentine startups
bun run .agents/skills/startupsargentina-search/cli/src/cli.ts search -q "python" --format table

# Full stack roles posted in the last two weeks
bun run .agents/skills/startupsargentina-search/cli/src/cli.ts search -q "full stack" --jobage 14 --format table

# Remote engineering roles, page 2 of the listing
bun run .agents/skills/startupsargentina-search/cli/src/cli.ts search --area engineering --remote remoto --page 2 --format table

# Data & AI roles (any mode)
bun run .agents/skills/startupsargentina-search/cli/src/cli.ts search --area data --format table

# Roles in Córdoba (city goes in the query)
bun run .agents/skills/startupsargentina-search/cli/src/cli.ts search -q "Córdoba" --format table

# Read one posting
bun run .agents/skills/startupsargentina-search/cli/src/cli.ts detail f0d5a302-5b45-494d-b96b-f3bc6c9acfc6 --format plain
```

## Output formats

| Format | Best for |
|--------|----------|
| `json` | Default - programmatic use (`/scrape`) |
| `table` | Quick scanning; the id (UUID) is the last column; `~` marks an approximate date |
| `plain` | Reading one posting (`detail`) |

Search JSON: `{ "meta": { "count", "page", "total"?, "truncated"?, "totalPages"? }, "results": [...] }`
(`total`/`truncated` for keyword search, `totalPages` for the browse listing). Each result
has `id`, `title`, `company`, `location`, `date` (YYYY-MM-DD), `url`, plus `dateText`
(what the site showed), `dateApproximate`, `department`, `workMode`, `companySlug`.
Missing values are `null`. Errors go to **stderr** as `{ "error": "...", "code": "..." }`
with exit code `1`.

## Notes

- Postings mix Spanish and English (many are synced from the employers' ATS:
  Greenhouse, Lever, ...). Search in both languages (`desarrollador`, `developer`).
- Keyword search also matches description text, so top hits can be off-title (a
  `python` search led with a fraud-strategist role); screen titles before reading.
- Keyword cards show "6 nov" without a year; the CLI picks the most recent such date.
- `workMode` on keyword results is whatever tag the card shows (`onsite`, `Full-time`),
  often absent; the browse listing shows Remoto/Híbrido/Presencial.
- Some descriptions show list items broken mid-sentence: the site's own renderer splits
  wrapped Markdown list items into separate paragraphs, and the CLI reproduces what a
  visitor sees.
- Backoff with jitter on 429/5xx (max 6 retries); a 404 is `NOT_FOUND`.
