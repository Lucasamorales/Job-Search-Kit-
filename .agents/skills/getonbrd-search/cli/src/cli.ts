#!/usr/bin/env bun
// Self-contained CLI for searching Get on Board (getonbrd.com), the LATAM tech
// job board, through its public JSON API. No external CLI framework and zero
// runtime dependencies, so it runs anywhere `bun` is available.
//
// Personal job search only: low volume, no bulk downloading, no model training
// (Get on Board's robots.txt Content-Signal is ai-train=no, use=reference).

import { runSearch, type SearchOpts } from "./commands/search.js"
import { runDetail, type DetailOpts } from "./commands/detail.js"

interface Flags {
  _: string[]
  [k: string]: string | boolean | string[]
}

// Flags that never take a value: the next token stays a positional/flag.
// (--remote takes an optional value, `remote`, like the other portal CLIs'
// `--remote <mode>`; validated in main.)
const BOOLEAN_FLAGS = new Set(["with-description", "help", "h"])

function parseFlags(argv: string[]): Flags {
  const flags: Flags = { _: [] }
  const alias: Record<string, string> = { q: "query", n: "limit" }
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i]
    if (a.startsWith("-")) {
      const key = alias[a.replace(/^-+/, "")] ?? a.replace(/^-+/, "")
      const next = argv[i + 1]
      if (BOOLEAN_FLAGS.has(key) || next === undefined || next.startsWith("-")) {
        flags[key] = true
      } else {
        flags[key] = next
        i++
      }
    } else {
      ;(flags._ as string[]).push(a)
    }
  }
  return flags
}

const HELP = `getonbrd-cli — search tech jobs on Get on Board (getonbrd.com, Latin America)

USAGE
  bun run src/cli.ts search -q "<keywords>" [flags]
  bun run src/cli.ts detail <id|url> [--format json|plain]

SEARCH FLAGS (at least one of --query, --remote, --country is required)
  --query, -q <text>      Keywords (title, skill, stack). Extra words narrow; quotes and OR do nothing.
  --remote [remote]       Only fully remote jobs (work from anywhere). The value is optional.
  --country <code>        Jobs open to people in this country (ISO alpha-2, e.g. ar, cl, mx),
                          including remote-from-that-country jobs. Cannot combine with --remote.
  --jobage <days>         Posted within N days. Client-side, on the fetched page only: results are
                          not strictly date-ordered, so recent postings can sit on later pages.
  --page <n>              1-indexed page (50 results/page). Default 1.
  --limit, -n <n>         Cap results emitted (client-side).
  --with-description      Include each posting's full text in JSON output (no extra requests).
  --format <fmt>          json (default) | table | plain.

EXAMPLES
  bun run src/cli.ts search -q "python" --country ar --format table
  bun run src/cli.ts search -q "full stack" --remote --jobage 14 --format table
  bun run src/cli.ts search -q "ai engineer" --limit 10 --with-description
  bun run src/cli.ts detail senior-ai-full-stack-engineer-common-forge-ventures-remote --format plain

Personal job search only — keep volume low (Get on Board public API).
`

const KNOWN_FLAGS: Record<string, Set<string>> = {
  search: new Set(["query", "remote", "country", "jobage", "page", "limit", "format", "with-description", "help", "h"]),
  detail: new Set(["format", "help", "h"]),
}

function fail(error: string, code: string): number {
  process.stderr.write(JSON.stringify({ error, code }) + "\n")
  return 1
}

/** Whole number >= 1, or null (after writing the error). Number(), not parseInt(): "0.5" must not become 0. */
function intFlag(name: string, raw: string | boolean | string[]): number | null {
  const val = typeof raw === "string" ? Number(raw.trim()) : NaN
  if (!Number.isInteger(val) || val < 1) {
    fail(`--${name} must be a whole number of at least 1, got "${raw}"`, "BAD_ARG")
    return null
  }
  return val
}

async function main(): Promise<number> {
  const flags = parseFlags(process.argv.slice(2))
  const cmd = (flags._ as string[])[0]

  if (!cmd || flags.help || flags.h) {
    process.stdout.write(HELP)
    return cmd ? 0 : 1
  }

  // Unknown flags are rejected, never silently dropped: a discarded filter
  // changes what the search returns with no error.
  const known = KNOWN_FLAGS[cmd]
  if (known) {
    for (const key of Object.keys(flags)) {
      if (key === "_" || known.has(key)) continue
      return fail(
        `unknown flag --${key} for '${cmd}' - flags are never silently ignored, because a discarded filter changes what the search returns; see --help for the supported flags`,
        "UNKNOWN_FLAG",
      )
    }
  }

  if (cmd === "search") {
    // A stray word (e.g. `search python` without -q, or `--remote python`)
    // would otherwise be dropped and the search run without it.
    const extra = (flags._ as string[]).slice(1)
    if (extra.length) {
      return fail(`unexpected argument "${extra[0]}" - pass keywords with --query/-q`, "BAD_ARG")
    }
    if (flags.query !== undefined && (typeof flags.query !== "string" || !flags.query.trim())) {
      return fail("--query requires a non-empty value", "BAD_ARG")
    }
    let country: string | undefined
    if (flags.country !== undefined) {
      if (typeof flags.country !== "string" || !/^[a-z]{2}$/i.test(flags.country.trim())) {
        return fail(`--country must be a two-letter ISO country code (e.g. ar, cl, mx), got "${flags.country}"`, "BAD_ARG")
      }
      country = flags.country.trim().toLowerCase()
    }
    if (flags.remote !== undefined && flags.remote !== true && !/^(remote|true)$/i.test(String(flags.remote).trim())) {
      return fail(
        `--remote takes no value (or "remote"); got "${flags.remote}". For remote-from-one-country jobs use --country`,
        "BAD_ARG",
      )
    }
    const remote = flags.remote !== undefined
    if (!flags.query && !remote && !country) {
      return fail(
        "search needs at least one of --query, --remote or --country (the Get on Board API rejects an unfiltered search)",
        "NO_QUERY",
      )
    }
    if (remote && country) {
      return fail(
        "--remote and --country cannot be combined (the API rejects the pair); run two searches instead",
        "CONFLICTING_FILTERS",
      )
    }
    const fmt = flags.format !== undefined ? String(flags.format) : "json"
    if (!["json", "table", "plain"].includes(fmt)) {
      return fail(`--format must be one of json|table|plain, got "${fmt}"`, "BAD_ARG")
    }
    let jobage: number | undefined
    let page = 1
    let limit: number | undefined
    if (flags.jobage !== undefined) {
      const v = intFlag("jobage", flags.jobage)
      if (v === null) return 1
      jobage = v
    }
    if (flags.page !== undefined) {
      const v = intFlag("page", flags.page)
      if (v === null) return 1
      page = v
    }
    if (flags.limit !== undefined) {
      const v = intFlag("limit", flags.limit)
      if (v === null) return 1
      limit = v
    }
    const opts: SearchOpts = {
      query: typeof flags.query === "string" ? flags.query.trim() : undefined,
      remote,
      country,
      jobage,
      page,
      limit,
      format: fmt as SearchOpts["format"],
      withDescription: flags["with-description"] === true,
    }
    return runSearch(opts)
  }

  if (cmd === "detail") {
    const id = (flags._ as string[])[1]
    if (!id) return fail("detail requires an <id|url>", "NO_ID")
    const fmt = flags.format !== undefined ? String(flags.format) : "json"
    if (!["json", "plain"].includes(fmt)) {
      return fail(`--format must be one of json|plain, got "${fmt}"`, "BAD_ARG")
    }
    const opts: DetailOpts = { id, format: fmt as DetailOpts["format"] }
    return runDetail(opts)
  }

  return fail(`Unknown command "${cmd}"`, "BAD_CMD")
}

main()
  .then((code) => process.exit(code))
  .catch((e) => {
    process.stderr.write(
      JSON.stringify({ error: e instanceof Error ? e.message : String(e), code: "INTERNAL_ERROR" }) + "\n",
    )
    process.exit(1)
  })
