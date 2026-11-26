import {
  API_URL,
  SITE,
  SOURCE,
  feedUrl,
  getFeed,
  htmlToText,
  jobTime,
  matchesRegion,
  matchesTerms,
  normalizeText,
  parseQuery,
  stripInvisible,
  tagSlug,
  toJob,
  writeError,
  type Feed,
  type Job,
  type RawJob,
  type RegionFilter,
} from "../helpers.js"

export interface SearchOpts {
  query?: string
  tag?: string
  region?: RegionFilter
  jobage?: number
  page: number
  limit: number
  format: "json" | "table" | "plain"
}

export const DEFAULT_LIMIT = 20

/** The visible text a query is matched against: title, company, tags and description. */
function haystack(raw: RawJob, job: Job): string {
  const description = typeof raw.description === "string" ? htmlToText(raw.description) : ""
  return normalizeText([job.title, job.company, job.tags.join(" "), description].join(" "))
}

/** Apply the client-side filters and paginate. */
export function filterJobs(raws: RawJob[], opts: SearchOpts, now = Date.now()): { total: number; results: Job[] } {
  const terms = opts.query ? parseQuery(opts.query) : []
  const minTime = opts.jobage ? now - opts.jobage * 86_400_000 : null
  const matched: Job[] = []
  const seen = new Set<string>()
  for (const raw of raws) {
    // One malformed record must not break the rest.
    try {
      const job = toJob(raw)
      if (!job || seen.has(job.id)) continue
      if (terms.length && !matchesTerms(haystack(raw, job), terms)) continue
      if (opts.region && !matchesRegion(job, opts.region)) continue
      if (minTime !== null) {
        const t = jobTime(raw)
        if (t === null || t < minTime) continue
      }
      seen.add(job.id)
      matched.push(job)
    } catch {
      continue
    }
  }
  const start = (opts.page - 1) * opts.limit
  return { total: matched.length, results: matched.slice(start, start + opts.limit) }
}

export type FeedChoice = { feed: Feed; tag: string | null; mode: "tag" | "latest" | "latest-after-empty-tag" }

/**
 * Which API feed to read. An explicit --tag is used as is. Otherwise a query is
 * first tried as a tag (`?tag=<slug>`, Remote OK's only server-side filter);
 * a tag with no jobs falls back to the latest-jobs feed. No query: latest feed.
 */
export async function chooseFeed(opts: SearchOpts): Promise<FeedChoice> {
  if (opts.tag) return { feed: await getFeed(feedUrl(opts.tag)), tag: opts.tag, mode: "tag" }
  const slug = opts.query ? tagSlug(opts.query) : null
  if (slug) {
    const tagged = await getFeed(feedUrl(slug))
    if (tagged.jobs.length) return { feed: tagged, tag: slug, mode: "tag" }
    return { feed: await getFeed(API_URL), tag: slug, mode: "latest-after-empty-tag" }
  }
  return { feed: await getFeed(API_URL), tag: null, mode: "latest" }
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

const ATTRIBUTION = `Source: ${SOURCE} (${SITE}) — link to each job's Remote OK URL when sharing.`

export async function runSearch(opts: SearchOpts): Promise<number> {
  try {
    const choice = await chooseFeed(opts)
    const { total, results: raw } = filterJobs(choice.feed.jobs, opts)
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
        tag: choice.tag,
        feed: choice.mode,
        feed_size: choice.feed.jobs.length,
        cached: choice.feed.fromCache,
      }
      process.stdout.write(JSON.stringify({ meta, results }, null, 2) + "\n")
    }
    return 0
  } catch (e) {
    writeError(e instanceof Error ? e.message : String(e), "SEARCH_FAILED")
    return 1
  }
}
