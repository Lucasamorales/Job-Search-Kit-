#!/usr/bin/env bun
// Self-contained CLI for We Work Remotely (weworkremotely.com): search over its
// public RSS feeds, detail from its public job pages. No external CLI framework
// and zero runtime dependencies, so it runs anywhere `bun` is available.

import { runSearch, PAGE_SIZE, type SearchOpts } from "./commands/search.js"
import { runDetail, type DetailOpts } from "./commands/detail.js"
import { CATEGORY_ALIASES, DEFAULT_CATEGORY, FEEDS, resolveCategories, writeError } from "./helpers.js"

const HELP = `weworkremotely-cli — search remote jobs on We Work Remotely (RSS feeds)

USAGE
  bun run src/cli.ts search [-q "<keywords>"] [flags]
  bun run src/cli.ts detail <id|url> [--format json|plain]

SEARCH FLAGS
  --query, -q <text>      Client-side filter over title, company, skills and
                          description. Words must all match (any order, whole words);
                          "double quotes" = exact phrase; uppercase OR = alternatives.
  --category <list>       Feeds to read, comma-separated. Default: ${DEFAULT_CATEGORY}
                          (= ${CATEGORY_ALIASES.dev.join(", ")}).
                          Values: ${[...Object.keys(CATEGORY_ALIASES), ...Object.keys(FEEDS)].join(", ")}.
  --region, -r <list>     Keep jobs whose region contains any of these (comma-separated,
                          case-insensitive), e.g. "anywhere,latin america".
  --jobage <days>         Keep jobs posted within N days.
  --page <n>              1-indexed page of ${PAGE_SIZE} over the filtered results. Default 1.
  --limit, -n <n>         Cap results emitted (client-side).
  --format <fmt>          json (default) | table | plain.

DETAIL
  <id> is the slug id from search (e.g. knack-cloud-engineer-1) or a
  https://weworkremotely.com/remote-jobs/<slug> URL.

EXAMPLES
  bun run src/cli.ts search -q "full stack" --region "anywhere,latin america" --format table
  bun run src/cli.ts search -q "python" --category back-end,full-stack --jobage 14 --format table
  bun run src/cli.ts search -q '"ai engineer" OR "machine learning"' --category all --format table
  bun run src/cli.ts detail knack-cloud-engineer-1 --format plain
`

interface FlagSpec {
  short?: string
}

const COMMAND_FLAGS: Record<string, Record<string, FlagSpec>> = {
  search: {
    query: { short: "q" },
    category: {},
    region: { short: "r" },
    jobage: {},
    page: {},
    limit: { short: "n" },
    format: {},
  },
  detail: { format: {} },
}

class ArgError extends Error {
  constructor(
    message: string,
    public code: string,
  ) {
    super(message)
  }
}

interface Parsed {
  positionals: string[]
  flags: Record<string, string>
  help: boolean
}

/**
 * Every option takes a value. Unknown flags are rejected rather than
 * discarded (a silently dropped filter changes what the search returns), and
 * an option followed by nothing or by another flag is a BAD_ARG rather than
 * being read as a boolean. A value that must begin with "-" uses --flag=value.
 */
function parseArgs(cmd: string, argv: string[]): Parsed {
  const spec = COMMAND_FLAGS[cmd] ?? {}
  const byShort = new Map(Object.entries(spec).flatMap(([k, v]) => (v.short ? [[v.short, k]] : [])))
  const out: Parsed = { positionals: [], flags: {}, help: false }
  for (let i = 0; i < argv.length; i++) {
    const tok = argv[i]
    if (tok === "--") {
      out.positionals.push(...argv.slice(i + 1))
      break
    }
    if (tok === "--help" || tok === "-h") {
      out.help = true
      continue
    }
    if (!tok.startsWith("-") || tok === "-") {
      out.positionals.push(tok)
      continue
    }
    const long = tok.startsWith("--")
    const body = tok.slice(long ? 2 : 1)
    const eq = body.indexOf("=")
    const rawName = eq === -1 ? body : body.slice(0, eq)
    const inline = eq === -1 ? undefined : body.slice(eq + 1)
    const name = long ? rawName : byShort.get(rawName)
    if (!name || !(name in spec)) {
      throw new ArgError(
        `unknown flag ${tok.split("=")[0]} for '${cmd}' - flags are never silently ignored, because a discarded filter changes what the search returns; see --help for the supported flags`,
        "UNKNOWN_FLAG",
      )
    }
    let value = inline
    if (value === undefined) {
      const next = argv[i + 1]
      if (next === undefined || (next.startsWith("-") && next !== "-")) {
        throw new ArgError(`option ${tok} requires a value`, "BAD_ARG")
      }
      value = next
      i++
    }
    out.flags[name] = value
  }
  return out
}

function positiveInt(name: string, raw: string): number {
  // Number(), not parseInt(): parseInt truncates "1.5" and accepts "7days".
  const val = Number(raw.trim())
  if (!raw.trim() || !Number.isInteger(val) || val < 1) {
    throw new ArgError(`--${name} must be a whole number of at least 1, got "${raw}"`, "BAD_ARG")
  }
  return val
}

function nonEmpty(name: string, raw: string): string {
  if (!raw.trim()) throw new ArgError(`--${name} requires a non-empty value`, "BAD_ARG")
  return raw.trim()
}

async function main(): Promise<number> {
  const argv = process.argv.slice(2)
  const cmd = argv[0]
  if (!cmd || cmd === "--help" || cmd === "-h" || cmd === "help") {
    process.stdout.write(HELP)
    return cmd ? 0 : 1
  }
  if (!(cmd in COMMAND_FLAGS)) {
    writeError(`Unknown command "${cmd}" - use search or detail`, "BAD_CMD")
    return 1
  }

  try {
    const { positionals, flags, help } = parseArgs(cmd, argv.slice(1))
    if (help) {
      process.stdout.write(HELP)
      return 0
    }

    if (cmd === "search") {
      if (positionals.length) {
        throw new ArgError(`unexpected argument "${positionals[0]}" - pass keywords with -q "<text>"`, "BAD_ARG")
      }
      const format = flags.format ?? "json"
      if (!["json", "table", "plain"].includes(format)) {
        throw new ArgError(`--format must be one of json|table|plain, got "${format}"`, "BAD_ARG")
      }
      let categories: string[]
      try {
        categories = resolveCategories(flags.category ?? DEFAULT_CATEGORY)
      } catch (e) {
        throw new ArgError(e instanceof Error ? e.message : String(e), "BAD_ARG")
      }
      const regions =
        flags.region !== undefined
          ? nonEmpty("region", flags.region).split(",").map((s) => s.trim()).filter(Boolean)
          : []
      const query = flags.query !== undefined ? nonEmpty("query", flags.query) : undefined
      if (query !== undefined && !/[a-z0-9]/i.test(query)) {
        throw new ArgError("--query has no searchable words", "BAD_ARG")
      }
      const opts: SearchOpts = {
        query,
        categories,
        regions,
        jobage: flags.jobage !== undefined ? positiveInt("jobage", flags.jobage) : undefined,
        page: flags.page !== undefined ? positiveInt("page", flags.page) : 1,
        limit: flags.limit !== undefined ? positiveInt("limit", flags.limit) : undefined,
        format: format as SearchOpts["format"],
      }
      return runSearch(opts)
    }

    // detail
    const id = positionals[0]
    if (!id) throw new ArgError("detail requires an <id|url>", "NO_ID")
    if (positionals.length > 1) throw new ArgError(`unexpected argument "${positionals[1]}"`, "BAD_ARG")
    const format = flags.format ?? "json"
    if (!["json", "plain"].includes(format)) {
      throw new ArgError(`--format must be one of json|plain, got "${format}"`, "BAD_ARG")
    }
    const opts: DetailOpts = { id, format: format as DetailOpts["format"] }
    return runDetail(opts)
  } catch (e) {
    if (e instanceof ArgError) {
      writeError(e.message, e.code)
      return 1
    }
    throw e
  }
}

main()
  .then((code) => process.exit(code))
  .catch((e) => {
    writeError(e instanceof Error ? e.message : String(e), "INTERNAL_ERROR")
    process.exit(1)
  })
