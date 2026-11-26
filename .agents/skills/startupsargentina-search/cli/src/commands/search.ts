import {
  BASE,
  KEYWORD_CAP,
  htmlFetch,
  parseKeywordResults,
  parseListing,
  stripInvisible,
  writeError,
  type JobCard,
} from "../helpers.js"

export const AREAS = [
  "product",
  "design",
  "engineering",
  "data",
  "sales",
  "marketing",
  "operations",
  "customer",
  "people",
  "finance_legal",
] as const

export interface SearchOpts {
  query?: string
  area?: string // listing only
  modo?: "remoto" | "hibrido" | "presencial" // listing only
  jobage?: number // days, filtered client-side
  page: number
  limit?: number
  format: "json" | "table" | "plain"
}

export function buildUrl(opts: SearchOpts): string {
  const params = new URLSearchParams()
  if (opts.query) {
    params.set("q", opts.query)
    return `${BASE}/jobs?${params.toString()}`
  }
  if (opts.area) params.set("area", opts.area)
  if (opts.modo) params.set("modo", opts.modo)
  if (opts.page > 1) params.set("page", String(opts.page))
  const qs = params.toString()
  return `${BASE}/empleos${qs ? `?${qs}` : ""}`
}

function renderTable(cards: JobCard[]): string {
  if (cards.length === 0) return "No results."
  const header =
    "TITLE".padEnd(42) + " " + "COMPANY".padEnd(20) + " " + "LOCATION".padEnd(28) + " " + "DATE".padEnd(11) + " ID"
  const rows = cards.map((c) => {
    const title = c.title.slice(0, 42).padEnd(42)
    const company = (c.company || "—").slice(0, 20).padEnd(20)
    const loc = (c.location || "—").slice(0, 28).padEnd(28)
    const date = ((c.date || "—") + (c.dateApproximate ? "~" : "")).padEnd(11)
    return `${title} ${company} ${loc} ${date} ${c.id}`
  })
  return [header, "-".repeat(header.length + 36), ...rows].join("\n")
}

export async function runSearch(opts: SearchOpts, today: Date = new Date()): Promise<number> {
  try {
    let cards: JobCard[]
    const meta: Record<string, unknown> = { count: 0, page: opts.page }
    if (opts.query) {
      // Keyword search renders one page of at most KEYWORD_CAP cards and has
      // no pagination: a later page is empty by construction (no request).
      if (opts.page > 1) {
        cards = []
        meta.total = null
        meta.note = `keyword search returns a single page of at most ${KEYWORD_CAP} results; --page applies to the browse listing (no --query)`
      } else {
        const html = await htmlFetch(buildUrl(opts))
        const parsed = parseKeywordResults(html, today)
        cards = parsed.cards
        meta.total = parsed.total
        meta.truncated = parsed.total !== null && parsed.total > parsed.cards.length
      }
    } else {
      const html = await htmlFetch(buildUrl(opts))
      const parsed = parseListing(html, today)
      // If the site answers with a different page than asked (e.g. clamping a
      // page past the end), emit nothing rather than another page's rows.
      cards = parsed.page !== null && parsed.page !== opts.page ? [] : parsed.cards
      meta.totalPages = parsed.totalPages
    }

    if (opts.jobage !== undefined) {
      const cutoff = new Date(today.getTime() - opts.jobage * 86400_000).toISOString().slice(0, 10)
      cards = cards.filter((c) => c.date !== null && c.date >= cutoff)
    }
    if (opts.limit !== undefined && opts.limit >= 0) cards = cards.slice(0, opts.limit)
    cards = stripInvisible(cards)
    meta.count = cards.length

    if (opts.format === "table") {
      process.stdout.write(renderTable(cards) + "\n")
    } else if (opts.format === "plain") {
      process.stdout.write(
        (cards.length === 0
          ? "No results."
          : cards
              .map(
                (c) =>
                  `${c.title}\n  ${c.company || "—"} · ${c.location || "—"} · ${c.date || "—"}${c.dateApproximate ? " (approx.)" : ""}\n  id: ${c.id}\n  ${c.url}`,
              )
              .join("\n\n")) + "\n",
      )
    } else {
      process.stdout.write(JSON.stringify({ meta, results: cards }, null, 2) + "\n")
    }
    return 0
  } catch (e) {
    writeError(e instanceof Error ? e.message : String(e), "SEARCH_FAILED")
    return 1
  }
}
