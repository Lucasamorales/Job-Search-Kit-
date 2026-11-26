# remotive-cli

CLI for searching remote jobs on [Remotive](https://remotive.com) through its public
JSON API.

**Data source**: `https://remotive.com/api/remote-jobs` (search; `detail` reads the same
feed and falls back to the job page's JSON-LD).
**Authentication**: none.
**Dependencies**: none at runtime (plain `bun` + `fetch`). `bun install` only pulls dev
type definitions for `bun run typecheck`.

> **Personal use only.** Remotive's `robots.txt` disallows `/api/*`, and its API terms
> require attribution (link to the Remotive job URL, name Remotive as the source) and
> low volume (max ~4 requests a day advised). The CLI caches the feed on disk for 6h,
> so searches and details within that window make no request. See `../SKILL.md`.

## Installation

```bash
cd .agents/skills/remotive-search/cli
bun install   # optional - only installs TypeScript dev types
```

## Commands

| Command | Description |
|---------|-------------|
| `search` | Filter the feed by keywords, candidate region, category and age |
| `detail <id\|url>` | One posting's full text (from the cached feed, else its page) |

`search` accepts `--format json|table|plain` (default `json`); `detail` accepts
`--format json|plain`. Errors go to **stderr** as `{ "error": "...", "code": "..." }`
with exit code `1`.

## Search flags

| Flag | Alias | Description |
|------|-------|-------------|
| `--query` | `-q` | Keywords, client-side whole-word match over title, company, category, tags and description. All words must match; `"double quotes"` = exact phrase; no OR. |
| `--region` | | Comma-separated places matched against `location` (title when no location); `latam` preset (worldwide, anywhere, global, latam, latin america, south america, americas, argentina); `none` = no location. |
| `--category` | | Remotive category from its start, e.g. `software-dev`. |
| `--jobage` | | Posted within N days. |
| `--page` | | 1-indexed page of `--limit` results. Default 1. |
| `--limit` | `-n` | Results per page. Default 20. |
| `--format` | | `json` \| `table` \| `plain`. |

## Quick examples

```bash
bun run src/cli.ts search -q python --format table
bun run src/cli.ts search -q "full stack" --region latam --format table
bun run src/cli.ts detail 2091165 --format plain
```

## Environment

| Variable | Default | Meaning |
|----------|---------|---------|
| `REMOTIVE_CACHE_DIR` | `<os tmpdir>/remotive-cli-cache` | Feed cache directory |
| `REMOTIVE_CACHE_TTL_MINUTES` | `360` | Cache freshness; `0` disables (avoid: request budget) |

## Tests

`bun run test` is network-free: unit tests run the parsers on trimmed fixtures
captured from the live API (`tests/fixtures/`), and CLI tests run the real CLI with a
fetch preload that routes `remotive.com` to a local fixture server and throws on any
other origin.
