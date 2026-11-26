# weworkremotely-cli

CLI for searching remote jobs on [We Work Remotely](https://weworkremotely.com).

**Data source**: WWR's public RSS feeds (`/remote-jobs.rss`, `/categories/<category>.rss`)
for `search`; the public job page `/remote-jobs/<slug>` for `detail`.
**Authentication**: none.
**Dependencies**: none (plain `bun` + `fetch` + regex parsing — no XML/HTML library).
`bun install` is optional and only pulls dev type definitions for `bun run typecheck`.

## Installation

```bash
cd .agents/skills/weworkremotely-search/cli
bun install   # optional — only installs TypeScript dev types
```

## Commands

| Command | Description |
|---------|-------------|
| `search` | Read feeds and filter client-side (`-q`, `--category`, `--region`, `--jobage`, `--page`, `--limit`, `--format`) |
| `detail <id\|url>` | Full detail for one posting (`--format json\|plain`) |

`search` accepts `--format json|table|plain` (default `json`); `detail` accepts
`--format json|plain`. Errors go to **stderr** as `{ "error": "...", "code": "..." }`
with exit code `1`. Unknown flags and flags without a value are rejected.

## Quick examples

```bash
bun run src/cli.ts search -q "full stack" -r "anywhere,latin america" --format table
bun run src/cli.ts search -q "python" --category back-end,full-stack --jobage 14 --format table
bun run src/cli.ts detail knack-cloud-engineer-1 --format plain
```

See `../SKILL.md` for the full flag reference and query syntax, and
`../url-reference.md` for feeds and page anchors.

## Tests

```bash
bun run test        # network-free: fixtures + a local server; no live requests
bun run typecheck
```

Fixtures in `tests/fixtures/` are a trimmed real feed (4 items) and a trimmed job
page, captured 2026-11-10.
