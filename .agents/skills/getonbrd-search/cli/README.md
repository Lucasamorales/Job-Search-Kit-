# getonbrd-cli

CLI for searching [Get on Board](https://www.getonbrd.com), the Latin American tech
job board, via its public JSON API.

**Data source**: `GET /api/v0/search/jobs` (search), the public job page plus
`GET /api/v0/companies/{id}/jobs` (detail). See `../url-reference.md`.
**Authentication**: none.
**Dependencies**: none at runtime (plain `bun` + `fetch`). `bun install` only pulls dev types.

> Personal job search only: keep volume low, no bulk downloading, no model training.

## Commands

| Command | Description |
|---------|-------------|
| `search` | Search jobs by keyword, fully remote, or country |
| `detail` | Full posting for one slug or getonbrd.com job URL |

```bash
bun run src/cli.ts search -q "python" --country ar --format table
bun run src/cli.ts search -q "ai engineer" --remote --jobage 14 --format table
bun run src/cli.ts search -q "full stack" --country ar --limit 10 --with-description
bun run src/cli.ts detail senior-ai-full-stack-engineer-common-forge-ventures-remote --format plain
```

## Search flags

| Flag | Alias | Description |
|------|-------|-------------|
| `--query` | `-q` | Keywords; extra words narrow; quotes do not narrow; `OR` is not a union. |
| `--remote` | | Fully remote only (value optional: `--remote` or `--remote remote`). |
| `--country` | | ISO alpha-2; includes remote-from-that-country jobs. Not with `--remote`. |
| `--jobage` | | Posted within N days (client-side, fetched page only; results are not strictly date-ordered). |
| `--page` | | 1-indexed, 50 per page. |
| `--limit` | `-n` | Client-side cap. |
| `--with-description` | | Full posting text in JSON results. |
| `--format` | | `json` (default) \| `table` \| `plain`. |

At least one of `--query`, `--remote`, `--country` is required. Errors go to stderr
as `{ "error", "code" }` with exit 1.

## Tests

```bash
bun test   # network-free: fixtures under tests/fixtures, served by a local server
```
