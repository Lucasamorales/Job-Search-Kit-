import {
  SEARCH_URL,
  jsonFetch,
  parseSearchResponse,
  stripInvisible,
  toResult,
  withinDays,
  writeError,
  ApiError,
  type JobResult,
} from "../helpers.js"

export const SORTS = ["relevant", "recent", "salaryAsc", "salaryDesc"] as const
export type Sort = (typeof SORTS)[number]

export interface SearchOpts {
  query?: string
  country?: string
  sort?: Sort
  jobage?: number
  page: number
  limit?: number
  format: "json" | "table" | "plain"
}

export function buildUrl(opts: SearchOpts): string {
  const params = new URLSearchParams()
  if (opts.query) params.set("q", opts.query)
  if (opts.country) params.set("country", opts.country)
  // There is no server-side age filter: --jobage filters the fetched page on
  // pubDate, which only makes sense on a newest-first page.
  const sort = opts.sort ?? (opts.jobage !== undefined ? "recent" : undefined)
  if (sort) params.set("sort", sort)
  if (opts.page > 1) params.set("page", String(opts.page))
  const qs = params.toString()
  return qs ? `${SEARCH_URL}?${qs}` : SEARCH_URL
}

function renderTable(rows: JobResult[]): string {
  if (rows.length === 0) return "No results."
  const header =
    "TITLE".padEnd(40) + " " + "COMPANY".padEnd(22) + " " + "LOCATION".padEnd(30) + " " + "DATE".padEnd(10) + " ID"
  const lines = rows.map((r) => {
    // The id goes last and untruncated so it can be copied straight into `detail`.
    const title = r.title.slice(0, 40).padEnd(40)
    const company = (r.company || "—").slice(0, 22).padEnd(22)
    const loc = (r.location || "—").slice(0, 30).padEnd(30)
    return `${title} ${company} ${loc} ${(r.date || "—").padEnd(10)} ${r.id}`
  })
  return [header, "-".repeat(header.length), ...lines].join("\n")
}

export async function runSearch(opts: SearchOpts): Promise<number> {
  try {
    const body = await jsonFetch(buildUrl(opts))
    if (body === null) {
      writeError("Himalayas search endpoint returned 404", "SEARCH_FAILED")
      return 1
    }
    const page = parseSearchResponse(body)
    let jobs = page.jobs
    if (opts.jobage !== undefined) jobs = jobs.filter((j) => withinDays(j, opts.jobage!))
    // Each job is mapped on its own, so one malformed entry cannot sink the page.
    let rows = stripInvisible(jobs.map(toResult).filter((r): r is JobResult => r !== null))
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
              // Himalayas' own estimate (can be a day old and run high).
              total: page.total,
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
    if (e instanceof ApiError && e.status === 400) {
      writeError(e.message, "BAD_ARG")
      return 1
    }
    writeError(e instanceof Error ? e.message : String(e), "SEARCH_FAILED")
    return 1
  }
}
