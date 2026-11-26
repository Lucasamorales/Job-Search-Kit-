import {
  SITE,
  SOURCE,
  getFeed,
  htmlToText,
  matchesRegion,
  matchesTerms,
  normalizeText,
  parseQuery,
  stripInvisible,
  timestamp,
  toJob,
  writeError,
  type Job,
  type RawJob,
  type RegionFilter,
} from "../helpers.js"

export interface SearchOpts {
  query?: string
  category?: string
  region?: RegionFilter
  jobage?: number
  page: number
  limit: number
  format: "json" | "table" | "plain"
}

export const DEFAULT_LIMIT = 20

/** The visible text a query is matched against: title, company, category, tags, job type and description. */
function haystack(raw: RawJob, job: Job): string {
  const description = typeof raw.description === "string" ? htmlToText(raw.description) : ""
  return normalizeText([job.title, job.company, job.category, job.job_type, job.tags.join(" "), description].join(" "))
}

/** Apply the client-side filters (the API ignores its own search parameters) and paginate. */
export function filterJobs(raws: RawJob[], opts: SearchOpts, now = Date.now()): { total: number; results: Job[] } {
  const terms = opts.query ? parseQuery(opts.query) : []
  const category = opts.category ? normalizeText(opts.category.replace(/-/g, " ")).trim() : ""
  const minTime = opts.jobage ? now - opts.jobage * 86_400_000 : null
  const matched: Job[] = []
  for (const raw of raws) {
    // One malformed record must not break the rest.
    try {
      const job = toJob(raw)
      if (!job) continue
      if (terms.length && !matchesTerms(haystack(raw, job), terms)) continue
      if (category && !normalizeText(job.category ?? "").startsWith(` ${category}`)) continue
      if (opts.region && !matchesRegion(job, opts.region)) continue
      if (minTime !== null) {
        const t = timestamp(raw.publication_date)
        if (t === null || t < minTime) continue
      }
      matched.push(job)
    } catch {
      continue
    }
  }
  const start = (opts.page - 1) * opts.limit
  return { total: matched.length, results: matched.slice(start, start + opts.limit) }
}

function renderTable(jobs: Job[]): string {
  if (jobs.length === 0) return "No results."
  const header = `${"ID".padEnd(8)} ${"TITLE".padEnd(40)} ${"COMPANY".padEnd(24)} ${"LOCATION".padEnd(28)} DATE`
  const rows = jobs.map(
    (j) =>
      `${j.id.padEnd(8)} ${j.title.slice(0, 40).padEnd(40)} ${(j.company || "—").slice(0, 24).padEnd(24)} ${(j.location || "—").slice(0, 28).padEnd(28)} ${j.date || "—"}`,
  )
  return [header, "-".repeat(header.length), ...rows].join("\n")
}

const ATTRIBUTION = `Source: ${SOURCE} (${SITE}) — link to each job's Remotive URL when sharing.`

export async function runSearch(opts: SearchOpts): Promise<number> {
  try {
    const feed = await getFeed()
    const { total, results: raw } = filterJobs(feed.jobs, opts)
    const results = stripInvisible(raw)

    if (opts.format === "table") {
      process.stdout.write(`${renderTable(results)}\n\n${total} match(es), page ${opts.page}. ${ATTRIBUTION}\n`)
    } else if (opts.format === "plain") {
      const body = results
        .map((j) => `${j.title}\n  ${j.company || "—"} · ${j.location || "—"} · ${j.date || "—"}\n  id: ${j.id}\n  ${j.url}`)
        .join("\n\n")
      process.stdout.write(`${body || "No results."}\n\n${ATTRIBUTION}\n`)
    } else {
      const meta = {
        count: results.length,
        page: opts.page,
        total,
        source: SOURCE,
        source_url: SITE,
        feed_size: feed.jobs.length,
        cached: feed.fromCache,
      }
      process.stdout.write(JSON.stringify({ meta, results }, null, 2) + "\n")
    }
    return 0
  } catch (e) {
    writeError(e instanceof Error ? e.message : String(e), "SEARCH_FAILED")
    return 1
  }
}
