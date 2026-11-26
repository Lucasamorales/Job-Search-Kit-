#!/usr/bin/env bun
// Self-contained CLI for searching remote jobs on Remote OK (remoteok.com) through
// its public JSON API. No external CLI framework and zero runtime dependencies,
// so it runs anywhere `bun` is available.
//
// Remote OK's API terms ask API users to link back to each job's Remote OK URL,
// mention Remote OK as the source, and not use its logo. Personal use: keep
// volume low. Feeds are cached on disk (default 60 min) so repeated searches and
// a detail right after a search cost no requests.

import { runSearch, DEFAULT_LIMIT, type SearchOpts } from "./commands/search.js"
import { runDetail, type DetailOpts } from "./commands/detail.js"
import { parseRegion, tagSlug } from "./helpers.js"

interface Flags {
  _: string[]
  [k: string]: string | boolean | string[]
}

const ALIAS: Record<string, string> = { q: "query", n: "limit" }

function parseFlags(argv: string[]): Flags {
  const flags: Flags = { _: [] }
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i]
    if (a.startsWith("-")) {
      const name = a.replace(/^-+/, "")
      const key = ALIAS[name] ?? name
      const next = argv[i + 1]
      if (next === undefined || next.startsWith("-")) {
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

const HELP = `remoteok-cli — search remote jobs on Remote OK (remoteok.com) via its public API

USAGE
  bun run src/cli.ts search [flags]
  bun run src/cli.ts detail <id|url> [--format json|plain]

SEARCH FLAGS
  --query, -q <text>      Keywords. First tried as a Remote OK tag (?tag=, words joined by
                          hyphens: "full stack" -> full-stack); if that tag has no jobs, the
                          latest-jobs feed is used instead. Either way every word must
                          appear (whole word) in title, company, tags or description;
                          "double quotes" make a contiguous phrase; no OR.
  --tag <tag>             Use exactly this Remote OK tag feed (no fallback), e.g. python.
  --region <places>       Keep postings whose location (title if none) names one of the
                          comma-separated places. "latam" = worldwide, anywhere, global,
                          latam, latin america, south america, americas, argentina.
                          "none" keeps postings with no location (common on Remote OK).
  --jobage <days>         Posted within N days (client-side).
  --page <n>              1-indexed page of --limit results. Default 1.
  --limit, -n <n>         Results per page. Default ${DEFAULT_LIMIT}.
  --format <fmt>          json (default) | table | plain.

EXAMPLES
  bun run src/cli.ts search -q python --format table
  bun run src/cli.ts search -q "full stack" --region latam,none --format table
  bun run src/cli.ts search --tag golang --jobage 14
  bun run src/cli.ts detail 1137572 --format plain

Personal use only. Source: Remote OK (https://remoteok.com) — link back to each job's
Remote OK URL; do not use the Remote OK logo. Feeds are cached on disk for 60 minutes.
`

const KNOWN_FLAGS: Record<string, Set<string>> = {
  search: new Set(["query", "tag", "region", "jobage", "page", "limit", "format", "help", "h"]),
  detail: new Set(["format", "help", "h"]),
}

function fail(error: string, code: string): number {
  process.stderr.write(JSON.stringify({ error, code }) + "\n")
  return 1
}

function intFlag(raw: string | boolean | string[]): number | null {
  // Number(), not parseInt(): parseInt truncates "0.5" to 0 and accepts "5x".
  const val = typeof raw === "string" ? Number(raw.trim()) : NaN
  return Number.isInteger(val) && val >= 1 ? val : null
}

async function main(): Promise<number> {
  const flags = parseFlags(process.argv.slice(2))
  const cmd = (flags._ as string[])[0]

  if (!cmd || flags.help || flags.h) {
    process.stdout.write(HELP)
    return cmd ? 0 : 1
  }

  // Unknown flags are rejected, never silently ignored: a discarded filter
  // changes what the search returns with exit 0.
  const known = KNOWN_FLAGS[cmd]
  if (known) {
    for (const key of Object.keys(flags)) {
      if (key === "_" || known.has(key)) continue
      return fail(`unknown flag --${key} for '${cmd}'; see --help for the supported flags`, "UNKNOWN_FLAG")
    }
  }

  if (cmd === "search") {
    for (const name of ["query", "tag", "region"]) {
      const v = flags[name]
      if (v !== undefined && (typeof v !== "string" || !v.trim())) {
        return fail(`--${name} requires a non-empty value`, "BAD_ARG")
      }
    }
    const fmt = flags.format !== undefined ? String(flags.format) : "json"
    if (!["json", "table", "plain"].includes(fmt)) {
      return fail(`--format must be one of json|table|plain, got "${fmt}"`, "BAD_ARG")
    }
    const ints: Record<string, number | undefined> = {}
    for (const name of ["jobage", "page", "limit"]) {
      if (flags[name] === undefined) continue
      const v = intFlag(flags[name])
      if (v === null) return fail(`--${name} must be a whole number of at least 1, got "${flags[name]}"`, "BAD_ARG")
      ints[name] = v
    }
    let tag: string | undefined
    if (typeof flags.tag === "string") {
      // One tag only: the API returns nothing for a comma list.
      if (flags.tag.includes(",")) return fail("--tag takes a single tag (Remote OK does not combine tags)", "BAD_ARG")
      tag = tagSlug(flags.tag) ?? undefined
      if (!tag) return fail("--tag names no tag", "BAD_ARG")
    }
    let region: SearchOpts["region"]
    if (typeof flags.region === "string") {
      region = parseRegion(flags.region)
      if (!region.terms.length && !region.none) return fail("--region names no place", "BAD_ARG")
    }
    const opts: SearchOpts = {
      query: typeof flags.query === "string" ? flags.query : undefined,
      tag,
      region,
      jobage: ints.jobage,
      page: ints.page ?? 1,
      limit: ints.limit ?? DEFAULT_LIMIT,
      format: fmt as SearchOpts["format"],
    }
    return runSearch(opts)
  }

  if (cmd === "detail") {
    const id = (flags._ as string[])[1]
    if (!id) return fail("detail requires an <id|url>", "NO_ID")
    const fmt = flags.format !== undefined ? String(flags.format) : "json"
    if (!["json", "plain"].includes(fmt)) return fail(`--format must be one of json|plain, got "${fmt}"`, "BAD_ARG")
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
