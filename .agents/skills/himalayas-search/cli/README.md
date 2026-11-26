# himalayas-cli

CLI for searching remote jobs through the [Himalayas](https://himalayas.app) public
Remote Jobs API.

**Data source**: `GET https://himalayas.app/jobs/api/search` and
`GET https://himalayas.app/jobs/api/companies/<company>/jobs/<slug>`.
**Authentication**: none.
**Dependencies**: none (plain `bun` + `fetch`). `bun install` is optional and only
pulls dev type definitions for `bun run typecheck`.

> API terms: apply via each job's `applyUrl` unchanged, credit Himalayas as the
> source, don't redistribute the jobs to other boards. Keep volume low.

## Installation

```bash
cd .agents/skills/himalayas-search/cli
bun install   # optional — only installs TypeScript dev types
```

## Commands

| Command | Description |
|---------|-------------|
| `search` | Search remote jobs (`-q`, `--country`, `--sort`, `--jobage`, `--page`, `--limit`, `--format`) |
| `detail <id\|url>` | Full detail for one job (`--format json\|plain`) |

`search` accepts `--format json|table|plain` (default `json`); `detail` accepts
`--format json|plain`. Errors go to **stderr** as `{ "error": "...", "code": "..." }`
with exit code `1`. Unknown flags and flags without a value are rejected.

## Quick examples

```bash
bun run src/cli.ts search -q "full stack" --country AR --format table
bun run src/cli.ts search -q "ai engineer" --country AR --jobage 7 --format table
bun run src/cli.ts detail motum/senior-full-stack-engineer-7533605446 --format plain
```

See `../SKILL.md` for the full flag reference and `../url-reference.md` for the API.

## Tests

```bash
bun run test        # network-free: fixtures + a local server; no live API calls
bun run typecheck
```

Fixtures in `tests/fixtures/` are trimmed real API responses captured 2026-11-10.
