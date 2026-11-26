#!/usr/bin/env bun
// Self-contained CLI for searching job postings on Startups Argentina
// (startupsargentina.com), the Argentine startup directory and job board. It
// reads the public, server-rendered pages only - robots.txt disallows /api/
// for every user agent, so the site's JSON endpoints are never called. Zero
// runtime dependencies: runs anywhere `bun` is available.
//
// Personal job search only: keep volume low.

import { AREAS, runSearch, type SearchOpts } from "./commands/search.js"
import { runDetail, type DetailOpts } from "./commands/detail.js"

interface Flags {
  _: string[]
  [k: string]: string | boolean | string[]
}

const BOOLEAN_FLAGS = new Set(["help", "h"])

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

const HELP = `startupsargentina-cli — buscar empleos en startups argentinas (startupsargentina.com)

USAGE
  bun run src/cli.ts search -q "<keywords>" [--jobage <days>] [--limit <n>] [--format json|table|plain]
  bun run src/cli.ts search [--area <area>] [--remote <mode>] [--page <n>] [flags]   (browse, no keywords)
  bun run src/cli.ts detail <id|url> [--format json|plain]

SEARCH FLAGS
  --query, -q <text>      Keywords (role, stack, seniority, company). Extra words narrow; OR is not a union.
                          Do not quote: a quoted query matches nothing. Up to 60 results, one page.
  --area <area>           Browse only: ${AREAS.join(", ")}.
  --remote <mode>         Browse only: remoto|hibrido|presencial (or remote|hybrid|onsite).
  --jobage <days>         Posted within N days (client-side; listing ages in weeks/months are approximate).
  --page <n>              Browse listing page (24 per page). With --query only page 1 has results.
  --limit, -n <n>         Cap results emitted (client-side).
  --format <fmt>          json (default) | table | plain.

EXAMPLES
  bun run src/cli.ts search -q "python" --format table
  bun run src/cli.ts search -q "full stack" --jobage 14 --format table
  bun run src/cli.ts search --area engineering --remote remoto --format table
  bun run src/cli.ts detail f0d5a302-5b45-494d-b96b-f3bc6c9acfc6 --format plain

Personal job search only — keep volume low.
`

const KNOWN_FLAGS: Record<string, Set<string>> = {
  search: new Set(["query", "area", "remote", "jobage", "page", "limit", "format", "help", "h"]),
  detail: new Set(["format", "help", "h"]),
}

const MODES: Record<string, SearchOpts["modo"]> = {
  remoto: "remoto",
  remote: "remoto",
  hibrido: "hibrido",
  "híbrido": "hibrido",
  hybrid: "hibrido",
  presencial: "presencial",
  onsite: "presencial",
  "on-site": "presencial",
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
    const extra = (flags._ as string[]).slice(1)
    if (extra.length) {
      return fail(`unexpected argument "${extra[0]}" - pass keywords with --query/-q`, "BAD_ARG")
    }
    if (flags.query !== undefined && (typeof flags.query !== "string" || !flags.query.trim())) {
      return fail("--query requires a non-empty value", "BAD_ARG")
    }
    const query = typeof flags.query === "string" ? flags.query.trim() : undefined

    let area: string | undefined
    if (flags.area !== undefined) {
      const v = typeof flags.area === "string" ? flags.area.trim().toLowerCase() : ""
      if (!(AREAS as readonly string[]).includes(v)) {
        return fail(`--area must be one of ${AREAS.join("|")}, got "${flags.area}"`, "BAD_ARG")
      }
      area = v
    }
    let modo: SearchOpts["modo"]
    if (flags.remote !== undefined) {
      const v = typeof flags.remote === "string" ? MODES[flags.remote.trim().toLowerCase()] : undefined
      if (!v) {
        const got = typeof flags.remote === "string" ? `"${flags.remote}"` : "no value"
        return fail(`--remote must be one of remoto|hibrido|presencial (or remote|hybrid|onsite), got ${got}`, "BAD_ARG")
      }
      modo = v
    }
    // The keyword page ignores the listing's area/modo filters; dropping them
    // silently would return unfiltered results as if they matched.
    if (query && (area || modo)) {
      return fail(
        "--area and --remote filter the browse listing and cannot be combined with --query (the keyword search page does not support them); run one or the other",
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
    const opts: SearchOpts = { query, area, modo, jobage, page, limit, format: fmt as SearchOpts["format"] }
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
