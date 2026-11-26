# startupsargentina-cli

CLI for searching job postings on [Startups Argentina](https://www.startupsargentina.com)
from its public, server-rendered pages.

**Data source**: `/jobs?q=` (keyword search), `/empleos` (browse listing),
`/empleos/<company>/<uuid>/<slug>` (detail). `/api/` is disallowed by robots.txt and is
never called. See `../url-reference.md`.
**Authentication**: none.
**Dependencies**: none at runtime (plain `bun` + `fetch` + regex parsing). `bun install`
only pulls dev types.

> Personal job search only: keep volume low.

## Commands

| Command | Description |
|---------|-------------|
| `search` | Keyword search (`-q`, up to 60 hits) or browse listing (`--area`, `--remote`, `--page`) |
| `detail` | Full posting for one UUID or startupsargentina.com posting URL |

```bash
bun run src/cli.ts search -q "python" --format table
bun run src/cli.ts search -q "full stack" --jobage 14 --format table
bun run src/cli.ts search --area engineering --remote remoto --format table
bun run src/cli.ts detail f0d5a302-5b45-494d-b96b-f3bc6c9acfc6 --format plain
```

## Search flags

| Flag | Alias | Description |
|------|-------|-------------|
| `--query` | `-q` | Keywords; extra words narrow; never quote (quoted queries match nothing); `OR` is not a union. |
| `--area` | | Browse only: product, design, engineering, data, sales, marketing, operations, customer, people, finance_legal. |
| `--remote` | | Browse only: remoto \| hibrido \| presencial (or remote \| hybrid \| onsite). |
| `--jobage` | | Posted within N days (client-side; listing ages in weeks/months are approximate). |
| `--page` | | Browse page (24 per page). With `--query` only page 1 has results. |
| `--limit` | `-n` | Client-side cap. |
| `--format` | | `json` (default) \| `table` \| `plain`. |

Errors go to stderr as `{ "error", "code" }` with exit 1.

## Tests

```bash
bun test   # network-free: fixtures under tests/fixtures, served by a local server
```
