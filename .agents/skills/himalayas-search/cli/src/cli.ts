#!/usr/bin/env bun
// Self-contained CLI for the Himalayas public Remote Jobs API (himalayas.app).
// No external CLI framework and zero runtime dependencies, so it runs anywhere
// `bun` is available with nothing installed beyond the repo clone.
//
// API terms (himalayas.app/terms#api): use each job's applicationLink unchanged
// to apply, credit Himalayas as the source, and do not redistribute the jobs to
// other boards or aggregators. This CLI is for one person's own job search.

import { runSearch, SORTS, type SearchOpts, type Sort } from "./commands/search.js"
import { runDetail, type DetailOpts } from "./commands/detail.js"
import { writeError } from "./helpers.js"

const HELP = `himalayas-cli — search remote jobs on Himalayas (himalayas.app public API)

USAGE
  bun run src/cli.ts search [-q "<keywords>"] [flags]
  bun run src/cli.ts detail <id|url> [--format json|plain]

SEARCH FLAGS
  --query, -q <text>      Keywords (title, skill, company). Optional.
  --country, -c <value>   Only jobs open to applicants in this country (server-side;
                          includes worldwide roles). ISO alpha-2 or name: AR, "Argentina",
                          BR, MX. Regions such as "LATAM" are rejected by the API.
  --sort <order>          relevant (default with -q) | recent | salaryAsc | salaryDesc.
  --jobage <days>         Keep jobs posted within N days. Client-side over the fetched
                          page; forces --sort recent unless --sort is given.
  --page <n>              1-indexed API page (20 jobs/page). Default 1.
  --limit, -n <n>         Cap results emitted (client-side).
  --format <fmt>          json (default) | table | plain.

DETAIL
  <id> is the "<company>/<job-slug>" id from search, or a
  https://himalayas.app/companies/<company>/jobs/<slug> URL.

EXAMPLES
  bun run src/cli.ts search -q "full stack" --country AR --format table
  bun run src/cli.ts search -q "ai engineer" --country Argentina --jobage 7 --format table
  bun run src/cli.ts search -q "python" --sort recent --limit 10
  bun run src/cli.ts detail lemon-io/senior-react-native-developer-5321943776 --format plain
`

interface FlagSpec {
  short?: string
}

const COMMAND_FLAGS: Record<string, Record<string, FlagSpec>> = {
  search: {
    query: { short: "q" },
    country: { short: "c" },
    sort: {},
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
    const [rawName, inline] = (() => {
      const body = tok.slice(long ? 2 : 1)
      const eq = body.indexOf("=")
      return eq === -1 ? [body, undefined] : [body.slice(0, eq), body.slice(eq + 1)]
    })()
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
      if (flags.sort !== undefined && !(SORTS as readonly string[]).includes(flags.sort)) {
        throw new ArgError(`--sort must be one of ${SORTS.join("|")}, got "${flags.sort}"`, "BAD_ARG")
      }
      const opts: SearchOpts = {
        query: flags.query !== undefined ? nonEmpty("query", flags.query) : undefined,
        country: flags.country !== undefined ? nonEmpty("country", flags.country) : undefined,
        sort: flags.sort as Sort | undefined,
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
