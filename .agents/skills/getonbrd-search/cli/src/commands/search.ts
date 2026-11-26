import {
  EXPAND,
  PAGE_SIZE,
  SEARCH_URL,
  jsonFetch,
  parseJob,
  stripInvisible,
  writeError,
  type ApiList,
  type JobResult,
} from "../helpers.js"

export interface SearchOpts {
  query?: string
  remote: boolean
  country?: string // ISO 3166-1 alpha-2, lowercase
  jobage?: number // days; filtered client-side (the API has no date parameter)
  page: number
  limit?: number
  format: "json" | "table" | "plain"
  withDescription: boolean
}

export function buildUrl(opts: SearchOpts): string {
  const params = new URLSearchParams()
  if (opts.query) params.set("query", opts.query)
  if (opts.remote) params.set("remote", "true")
  if (opts.country) params.set("country_code", opts.country)
  params.set("per_page", String(PAGE_SIZE))
  params.set("page", String(opts.page))
  params.set("expand", EXPAND)
  return `${SEARCH_URL}?${params.toString()}`
}

function renderTable(jobs: JobResult[]): string {
  if (jobs.length === 0) return "No results."
  // The id (a slug) goes last and untruncated: it is what `detail` needs.
  const header = "TITLE".padEnd(40) + " " + "COMPANY".padEnd(22) + " " + "LOCATION".padEnd(30) + " " + "DATE".padEnd(10) + " ID"
  const rows = jobs.map((j) => {
    const title = j.title.slice(0, 40).padEnd(40)
    const company = (j.company || "—").slice(0, 22).padEnd(22)
    const loc = (j.location || "—").slice(0, 30).padEnd(30)
    return `${title} ${company} ${loc} ${(j.date || "—").padEnd(10)} ${j.id}`
  })
  return [header, "-".repeat(header.length + 40), ...rows].join("\n")
}

export async function runSearch(opts: SearchOpts): Promise<number> {
  try {
    const body = await jsonFetch<ApiList>(buildUrl(opts))
    if (!body || !Array.isArray(body.data)) {
      writeError("Unexpected response from the Get on Board search API (no data array)", "SEARCH_FAILED")
      return 1
    }
    let jobs = body.data.map((j) => parseJob(j, opts.withDescription && opts.format === "json"))
    if (opts.jobage !== undefined) {
      const cutoff = new Date(Date.now() - opts.jobage * 86400_000).toISOString().slice(0, 10)
      jobs = jobs.filter((j) => j.date !== null && j.date >= cutoff)
    }
    if (opts.limit !== undefined && opts.limit >= 0) jobs = jobs.slice(0, opts.limit)
    jobs = stripInvisible(jobs)

    if (opts.format === "table") {
      process.stdout.write(renderTable(jobs) + "\n")
    } else if (opts.format === "plain") {
      process.stdout.write(
        (jobs.length === 0
          ? "No results."
          : jobs
              .map((j) => `${j.title}\n  ${j.company || "—"} · ${j.location || "—"} · ${j.date || "—"}\n  id: ${j.id}\n  ${j.url}`)
              .join("\n\n")) + "\n",
      )
    } else {
      process.stdout.write(
        JSON.stringify(
          {
            meta: {
              count: jobs.length,
              page: opts.page,
              totalPages: typeof body.meta?.total_pages === "number" ? body.meta.total_pages : null,
              perPage: PAGE_SIZE,
            },
            results: jobs,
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
