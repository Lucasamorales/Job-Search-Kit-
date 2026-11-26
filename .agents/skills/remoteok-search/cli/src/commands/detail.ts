import {
  API_URL,
  SITE,
  SOURCE,
  freshCachedFeeds,
  getFeed,
  httpFetch,
  pageUrlForId,
  parseFeed,
  parseJobPage,
  stripInvisible,
  toJobDetail,
  writeError,
  type JobDetail,
  type RawJob,
} from "../helpers.js"

export interface DetailOpts {
  id: string
  format: "json" | "plain"
}

const REMOTEOK_HOST = /^(?:www\.)?remoteok\.(?:com|io)$/i

/**
 * Accept a numeric Remote OK job id, a remoteok.com job URL
 * (`/remote-jobs/<slug>-<id>` or `/remote-jobs/<id>`, any host case, with or
 * without scheme) or a bare `<slug>-<id>`. A URL on any other host - such as an
 * employer apply link quoted inside a description - is rejected before any
 * request. Host and path go through real URL parsing, so look-alike hosts
 * (remoteok.com.evil.io) and userinfo tricks (remoteok.com@evil.io) fall on the
 * reject side.
 */
export function normalizeId(input: string): string | null {
  const trimmed = input.trim()
  if (/^\d{3,}$/.test(trimmed)) return trimmed
  const hasScheme = /^https?:\/\//i.test(trimmed)
  if (hasScheme || /^[a-z0-9.-]+\.[a-z]{2,}(\/|$)/i.test(trimmed)) {
    let parsed: URL
    try {
      parsed = new URL(hasScheme ? trimmed : `https://${trimmed}`)
    } catch {
      return null
    }
    if (!REMOTEOK_HOST.test(parsed.hostname)) return null
    const m = parsed.pathname.match(/^\/remote-jobs\/(?:[a-z0-9-]*-)?(\d{3,})\/?$/i)
    return m ? m[1] : null
  }
  const slug = trimmed.match(/^[a-z0-9-]*-(\d{3,})$/i)
  return slug ? slug[1] : null
}

function findIn(jobs: RawJob[], id: string): JobDetail | null {
  const raw = jobs.find((j) => String(j.id) === id)
  return raw ? toJobDetail(raw) : null
}

/**
 * Feed first, since the API's description is HTML with its paragraph breaks:
 * 1. any fresh cached feed (a `detail` after a `search` costs no request),
 * 2. the latest-jobs feed (cached for the next call),
 * 3. the remoteok.com job page's schema.org JobPosting JSON-LD, whose
 *    description is flattened text - used only when the id is in no feed.
 */
async function lookup(id: string): Promise<JobDetail | null> {
  for (const body of freshCachedFeeds()) {
    try {
      const hit = findIn(parseFeed(body), id)
      if (hit) return hit
    } catch {
      continue
    }
  }
  try {
    const hit = findIn((await getFeed(API_URL)).jobs, id)
    if (hit) return hit
  } catch {
    // The feed being unavailable is not fatal: try the page.
  }
  const html = await httpFetch(pageUrlForId(id), "text/html,application/xhtml+xml")
  return html ? parseJobPage(html, id) : null
}

export async function runDetail(opts: DetailOpts): Promise<number> {
  const id = normalizeId(opts.id)
  if (!id) {
    writeError(`Could not parse a Remote OK job id from "${opts.id}" (expected an id or a remoteok.com job URL)`, "BAD_ID")
    return 1
  }
  try {
    const found = await lookup(id)
    if (!found) {
      writeError(`Remote OK job ${id} not found`, "NOT_FOUND")
      return 1
    }
    const job = stripInvisible(found)
    if (opts.format === "plain") {
      const head = [
        job.title,
        `${job.company || "—"} · ${job.location || "—"} · ${job.date || "—"}`,
        job.salary ? `Salary: ${job.salary}` : "",
        job.employment_type ? `Type: ${job.employment_type}` : "",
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
