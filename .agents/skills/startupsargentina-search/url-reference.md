# Startups Argentina reference

What this skill depends on. Update this file when the site's markup changes.
Verified live on 2026-11-10/11. The site is a Next.js App Router app (Turbopack
build) on Cloudflare; logos come from Supabase storage. Pages are server-rendered,
so the HTML a plain GET returns already holds the results.

## Access

- `robots.txt`: `User-agent: *` -> `Allow: /`, but **`Disallow: /api/`** (also `/admin/`,
  `/internal/`, `/auth/`, `/ingest/`, `/alerts/confirm`, `/alerts/unsubscribe`).
  Named AI crawlers (ClaudeBot, anthropic-ai, GPTBot, CCBot, ...) are disallowed
  entirely. Content-Signal: `ai-train=no, search=yes, ai-input=yes`.
- The browser UI's keyword search calls `GET /api/jobs/keyword-search?q=` and its AI
  search `POST /api/jobs/natural-search`; an MCP server lives at `/api/mcp` (OAuth).
  **All are under `/api/` and are not used.**
- Terms (`/terminos`): about submissions, accounts, CV processing; nothing on scraping
  or automated access.
- Supabase is the site's database, but this CLI does not talk to it.
- The CLI sends `User-Agent: Mozilla/5.0 (compatible; startupsargentina-cli/1.0)`.

| Page | Used by |
|------|---------|
| `GET /jobs?q=<keywords>` | `search --query` |
| `GET /empleos[?area=&modo=&page=]` | `search` without `--query` |
| `GET /empleos/<company>/<uuid>/<slug>` | `detail` |
| `GET /empleos/x/<uuid>/x` -> **308** to the canonical URL | `detail <uuid>` |

`/empleos/<uuid>` and `/empleos/<company>/<uuid>` (no slug) are **404**.

## Keyword search: `/jobs?q=`

- `q` is URL-encoded (`full+stack`). `page` and `modo` are ignored on this page.
- At most **60** `<article class="job-card">` are rendered (e.g. 194 matches -> 60 cards);
  no pagination control exists.
- Total: `<p class="..._keywordResultCount">45<!-- --> vacantes encontradas para “...”</p>`
  (React comment nodes between the parts). 0 results: count `0` plus a `..._keywordEmpty` block.
- Each card (classes are stable BEM names; the `LCpb6W_`-style CSS-module classes are
  hashed per build and are **not** used as anchors):

```html
<article class="job-card" style="opacity:0;...">
  <div class="job-card__company">... <a href="/startups/sezzle">Sezzle</a><span>Fintech / ...</span></div>
  <div class="job-card__role"><span>6 nov</span>
    <h2><a href="/empleos/sezzle/<uuid>/<slug>?from=jobs&amp;q=...">Title</a></h2>
    <p>DV-Development</p></div>                       <!-- department -->
  <div class="job-card__meta"><span> Argentina</span><span> onsite</span></div>  <!-- location, tags -->
  <div class="...JobCardActions"> ... <a class="job-card__apply" href="<employer ATS>?utm_...">Aplicar</a></div>
</article>
```

- Query behaviour (portal-reported totals, 2026-11-10): `full stack` 45; `"full stack"`,
  `'full stack'`, `"stack full"` 0; `full OR stack` 45; `full` 194; `stack` 50;
  `engineer` 194; `ai engineer` 182; `data` 144; `zzqxv` 0.
- The page's embedded RSC payload also carries `postedAt` ISO timestamps; the CLI does
  not parse it (it reads visible markup only) and infers the year for "6 nov".

## Browse listing: `/empleos`

| Param | CLI flag | Values |
|-------|----------|--------|
| `area` | `--area` | `product`, `design`, `engineering`, `data`, `sales`, `marketing`, `operations`, `customer`, `people`, `finance_legal` |
| `modo` | `--remote` | `remoto`, `hibrido`, `presencial` |
| `page` | `--page` | 1-indexed, 24 rows per page; parameters combine |

- Hero: `<p>419<!-- --> vacantes abiertas ...</p>` (always the unfiltered total).
- Pager: `<span>Página <!-- -->2<!-- --> de <!-- -->2</span>` -> `meta.totalPages`.
- Row: `<a class="..._row" href="/empleos/<company>/<uuid>/<slug>">` containing
  `<strong>Title</strong><span><b>Company</b> · location · Remoto · hace 3 semanas</span>`.
  The mode and the age are optional; ages seen: `ayer`, `hace N días`, `hace N semanas`,
  `hace N meses`.

## Detail: `/empleos/<company>/<uuid>/<slug>`

- `<script type="application/ld+json">` with a schema.org `JobPosting`: `title`,
  `description` (Markdown), `datePosted` (ISO), `hiringOrganization.name`,
  `jobLocation.address`, `identifier.value` (= uuid), `url` (canonical).
  The CLI uses it for `datePosted` and `url`, and as a fallback for title/company.
- Visible markup: `<header class="job-detail-hero">` with `<h1>`, `<a class="job-detail-company">`
  + `<span>department</span>`, and `<dl class="job-detail-facts">` (`Ubicación`, `Publicada`
  "6 de noviembre de 2026", sometimes `Modalidad`, `Tipo`).
- Apply: `<a class="job-detail-apply__button" href="<employer ATS>?utm_source=startupsargentina&...">`.
- Description: `<div class="job-description">` (rendered Markdown: `h4`, `p`, `ul/li`).
  Quirk: wrapped list items in the source Markdown are rendered as a one-line `<ul><li>`
  followed by a `<p>` with the continuation.
