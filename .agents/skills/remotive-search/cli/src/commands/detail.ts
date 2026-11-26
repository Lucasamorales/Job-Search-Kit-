import {
  SITE,
  SOURCE,
  getFeed,
  httpFetch,
  pageUrlForId,
  parseJobPage,
  stripInvisible,
  toJobDetail,
  writeError,
  type JobDetail,
} from "../helpers.js"

export interface DetailOpts {
  id: string
  format: "json" | "plain"
}

const REMOTIVE_HOST = /^(?:www\.)?remotive\.(?:com|io)$/i

/**
 * Accept a numeric Remotive job id, a remotive.com job URL
 * (`/remote-jobs/<category>/<slug>-<id>`, with or without scheme) or a bare
 * `<slug>-<id>`. A URL on any other host - such as an employer apply link
 * quoted inside a description - is rejected before any request. Host and path
 * go through real URL parsing, so look-alike hosts (remotive.com.evil.io) and
 * userinfo tricks (remotive.com@evil.io) fall on the reject side.
 */
export function normalizeId(input: string): { id: string; url: string | null } | null {
  const trimmed = input.trim()
  if (/^\d{3,}$/.test(trimmed)) return { id: trimmed, url: null }
  const hasScheme = /^https?:\/\//i.test(trimmed)
  if (hasScheme || /^[a-z0-9.-]+\.[a-z]{2,}(\/|$)/i.test(trimmed)) {
    let parsed: URL
    try {
      parsed = new URL(hasScheme ? trimmed : `https://${trimmed}`)
    } catch {
      return null
    }
    if (!REMOTIVE_HOST.test(parsed.hostname)) return null
    const m = parsed.pathname.match(/^\/remote-jobs\/[a-z0-9-]+\/(?:[a-z0-9-]*-)?(\d{3,})\/?$/i)
    return m ? { id: m[1], url: `${SITE}${parsed.pathname.replace(/\/$/, "")}` } : null
  }
  const slug = trimmed.match(/^[a-z0-9-]*-(\d{3,})$/i)
  return slug ? { id: slug[1], url: null } : null
}

/**
 * Feed first: the (cached) API feed carries the full HTML description and the
 * candidate_required_location field. A posting that has left the feed is read
 * from its remotive.com page's schema.org JobPosting JSON-LD instead.
 */
async function lookup(id: string, url: string | null): Promise<JobDetail | null> {
  try {
    const feed = await getFeed()
    const raw = feed.jobs.find((j) => String(j.id) === id)
    const job = raw ? toJobDetail(raw) : null
    if (job) return job
  } catch {
    // The feed being unavailable (or rate-limited) is not fatal: try the page.
  }
  const html = await httpFetch(url ?? pageUrlForId(id), "text/html,application/xhtml+xml")
  return html ? parseJobPage(html, id) : null
}

export async function runDetail(opts: DetailOpts): Promise<number> {
  const parsed = normalizeId(opts.id)
  if (!parsed) {
    writeError(`Could not parse a Remotive job id from "${opts.id}" (expected an id or a remotive.com job URL)`, "BAD_ID")
    return 1
  }
  try {
    const found = await lookup(parsed.id, parsed.url)
    if (!found) {
      writeError(`Remotive job ${parsed.id} not found`, "NOT_FOUND")
      return 1
    }
    const job = stripInvisible(found)
    if (opts.format === "plain") {
      const head = [
        job.title,
        `${job.company || "—"} · ${job.location || "—"} · ${job.date || "—"}`,
        job.category ? `Category: ${job.category}` : "",
        job.job_type ? `Type: ${job.job_type}` : "",
        job.salary ? `Salary: ${job.salary}` : "",
        job.tags.length ? `Tags: ${job.tags.join(", ")}` : "",
      ].filter(Boolean)
      const lines = [...head, "", job.description || "(no description)", "", `URL: ${job.url}`, `Source: ${SOURCE} (${SITE})`]
      process.stdout.write(lines.join("\n") + "\n")
    } else {
      process.stdout.write(JSON.stringify(job, null, 2) + "\n")
    }
    return 0
  } catch (e) {
    writeError(e instanceof Error ? e.message : String(e), "DETAIL_FAILED")
    return 1
  }
}
