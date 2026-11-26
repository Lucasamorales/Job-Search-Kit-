import {
  BASE_URL,
  FEEDS,
  compileQuery,
  matchesQuery,
  matchesRegion,
  mergeItems,
  parseFeed,
  stripInvisible,
  textFetch,
  toResult,
  writeError,
  type FeedItem,
  type JobResult,
} from "../helpers.js"

/** Client-side page size: the feeds have no pagination of their own. */
export const PAGE_SIZE = 25

export interface SearchOpts {
  query?: string
  categories: string[]
  regions: string[]
  jobage?: number
  page: number
  limit?: number
  format: "json" | "table" | "plain"
}

export function filterItems(items: FeedItem[], opts: SearchOpts, now = Date.now()): FeedItem[] {
  const alts = opts.query ? compileQuery(opts.query) : []
  const cutoff = opts.jobage !== undefined ? now - opts.jobage * 86400000 : null
  return items.filter(
    (item) =>
      (cutoff === null || (item.timestamp !== null && item.timestamp >= cutoff)) &&
      matchesRegion(item, opts.regions) &&
      matchesQuery(item, alts),
  )
}

function renderTable(rows: JobResult[]): string {
  if (rows.length === 0) return "No results."
  const header =
    "TITLE".padEnd(40) + " " + "COMPANY".padEnd(22) + " " + "LOCATION".padEnd(22) + " " + "DATE".padEnd(10) + " ID"
  const lines = rows.map((r) => {
    // The id goes last and untruncated so it can be copied straight into `detail`.
    const title = r.title.slice(0, 40).padEnd(40)
    const company = (r.company || "—").slice(0, 22).padEnd(22)
    const loc = (r.location || "—").slice(0, 22).padEnd(22)
    return `${title} ${company} ${loc} ${(r.date || "—").padEnd(10)} ${r.id}`
  })
  return [header, "-".repeat(header.length), ...lines].join("\n")
}

export async function runSearch(opts: SearchOpts): Promise<number> {
  try {
    // Sequential, not parallel: a handful of small requests, politely spaced by
    // their own latency.
    const feeds: FeedItem[][] = []
    for (const key of opts.categories) {
      const xml = await textFetch(`${BASE_URL}${FEEDS[key]}`)
      if (!xml) throw new Error(`Feed not found (404): ${BASE_URL}${FEEDS[key]}`)
      if (!/<rss[\s>]/i.test(xml)) throw new Error(`Not an RSS feed: ${BASE_URL}${FEEDS[key]}`)
      feeds.push(parseFeed(xml))
    }
    const matched = filterItems(mergeItems(feeds), opts)
    const start = (opts.page - 1) * PAGE_SIZE
    let rows = stripInvisible(matched.slice(start, start + PAGE_SIZE).map(toResult))
    if (opts.limit !== undefined) rows = rows.slice(0, opts.limit)

    if (opts.format === "table") {
      process.stdout.write(renderTable(rows) + "\n")
    } else if (opts.format === "plain") {
      process.stdout.write(
        (rows.length === 0
          ? "No results."
          : rows
              .map(
                (r) =>
                  `${r.title}\n  ${r.company || "—"} · ${r.location || "—"} · ${r.date || "—"}\n  id: ${r.id}\n  ${r.url}`,
              )
              .join("\n\n")) + "\n",
      )
    } else {
      process.stdout.write(
        JSON.stringify(
          {
            meta: {
              count: rows.length,
              page: opts.page,
              // Matches across the fetched feeds before paging (the feeds
              // themselves report no totals).
              total: matched.length,
              categories: opts.categories,
            },
            results: rows,
          },
          null,
          2,
        ) + "\n",
      )
    }
    return 0
  } catch (e) {
    writeError(e instanceof Error ? e.message : String(e), "SEARCH_FAILED")
    return 1
  }
}
