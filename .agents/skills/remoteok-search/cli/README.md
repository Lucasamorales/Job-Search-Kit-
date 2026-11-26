# remoteok-cli

CLI for searching remote jobs on [Remote OK](https://remoteok.com) through its public
JSON API.

**Data source**: `https://remoteok.com/api` and `https://remoteok.com/api?tag=<tag>`
(search; `detail` reads the cached/latest feed and falls back to the job page's JSON-LD).
**Authentication**: none.
**Dependencies**: none at runtime (plain `bun` + `fetch`). `bun install` only pulls dev
type definitions for `bun run typecheck`.

> **Remote OK API terms.** Link back to each job's Remote OK URL and mention Remote OK
> as the source; do not use the Remote OK logo. Personal use, low volume - feeds are
> cached on disk for 60 minutes. See `../SKILL.md`.

## Installation

```bash
cd .agents/skills/remoteok-search/cli
bun install   # optional - only installs TypeScript dev types
```

## Commands

| Command | Description |
|---------|-------------|
| `search` | Tag feed or latest feed, filtered by keywords, candidate region and age |
| `detail <id\|url>` | One posting's full text (cached feed, latest feed, else its page) |

`search` accepts `--format json|table|plain` (default `json`); `detail` accepts
`--format json|plain`. Errors go to **stderr** as `{ "error": "...", "code": "..." }`
with exit code `1`.

## Search flags

| Flag | Alias | Description |
|------|-------|-------------|
| `--query` | `-q` | Keywords: tried as a tag (`full stack` → `?tag=full-stack`), latest feed if that tag is empty; then a client-side whole-word match over title, company, tags and description. `"double quotes"` = exact phrase; no OR. |
| `--tag` | | Exactly one Remote OK tag feed, no fallback. |
| `--region` | | Comma-separated places matched against `location` (title when no location); `latam` preset; `none` = no location (common). |
| `--jobage` | | Posted within N days. |
| `--page` | | 1-indexed page of `--limit` results. Default 1. |
| `--limit` | `-n` | Results per page. Default 20. |
| `--format` | | `json` \| `table` \| `plain`. |

## Quick examples

```bash
bun run src/cli.ts search -q python --format table
bun run src/cli.ts search -q "full stack" --region latam,none --format table
bun run src/cli.ts detail 1137572 --format plain
```

## Environment

| Variable | Default | Meaning |
|----------|---------|---------|
| `REMOTEOK_CACHE_DIR` | `<os tmpdir>/remoteok-cli-cache` | Feed cache directory |
| `REMOTEOK_CACHE_TTL_MINUTES` | `60` | Cache freshness; `0` disables |

## Tests

`bun run test` is network-free: unit tests run the parsers on trimmed fixtures
captured from the live API (`tests/fixtures/`), and CLI tests run the real CLI with a
fetch preload that routes `remoteok.com` to a local fixture server and throws on any
other origin.
