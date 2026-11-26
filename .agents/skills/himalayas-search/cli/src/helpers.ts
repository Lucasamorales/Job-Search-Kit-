// Data source: the Himalayas public Remote Jobs API (https://himalayas.app/api).
// No authentication required (a free key only raises rate limits, and this CLI
// does not use one). Search is GET /jobs/api/search (20 jobs per page); one job
// is GET /jobs/api/companies/<company>/jobs/<slug>. Both return JSON, so the only
// HTML this CLI handles is each job's sanitized `description`.
//
// Everything the API returns is third-party data: it goes through visibleHtml
// and stripInvisible before any output format sees it.

export const BASE_URL = "https://himalayas.app"
export const SEARCH_URL = `${BASE_URL}/jobs/api/search`
export const JOB_API_PREFIX = `${BASE_URL}/jobs/api/companies`

export function writeError(error: string, code: string): void {
  process.stderr.write(JSON.stringify({ error, code }) + "\n")
}

const UA = "Mozilla/5.0 (compatible; himalayas-cli/1.0)"

/** An HTTP error the API answered deliberately (400 bad filter, 410 closed, ...). */
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public body: unknown,
  ) {
    super(message)
  }
}

/**
 * Fetch JSON with exponential backoff + jitter on 429/5xx (max 6 retries).
 * Returns null on a 404. Any other non-2xx status throws ApiError carrying the
 * API's own `errors` text (e.g. 400 "Invalid country", 410 closed job) - those
 * are answers, not transient failures, so they are not retried.
 */
export async function jsonFetch(url: string): Promise<unknown | null> {
  const maxRetries = 6
  let delay = 500
  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    const response = await fetch(url, {
      headers: { "User-Agent": UA, Accept: "application/json" },
      redirect: "follow",
      signal: AbortSignal.timeout(15000),
    })
    if (response.status === 429 || response.status >= 500) {
      if (attempt === maxRetries) {
        throw new Error(`Request failed: ${response.status} ${response.statusText}`)
      }
      const jitter = Math.floor(Math.random() * 500)
      await new Promise((r) => setTimeout(r, delay + jitter))
      delay = Math.min(delay * 2, 8000)
      continue
    }
    if (response.status === 404) return null
    const text = await response.text()
    let body: unknown = null
    try {
      body = text ? JSON.parse(text) : null
    } catch {
      body = null
    }
    if (!response.ok) {
      const apiMsg =
        body && typeof body === "object" && typeof (body as { errors?: unknown }).errors === "string"
          ? (body as { errors: string }).errors
          : `${response.status} ${response.statusText}`
      throw new ApiError(`Himalayas API: ${apiMsg}`, response.status, body)
    }
    if (body === null) throw new Error("Himalayas API returned a non-JSON response")
    return body
  }
  throw new Error("Request failed after max retries")
}

/**
 * Convert a Unicode code point to a string. Uses `fromCodePoint` (not
 * `fromCharCode`) so supplementary-plane code points (e.g. emoji, U+1F600)
 * decode correctly, and drops out-of-range values instead of throwing.
 */
function numericEntity(cp: number): string {
  return cp >= 0 && cp <= 0x10ffff ? String.fromCodePoint(cp) : ""
}

const NAMED_ENTITIES: Record<string, string> = {
  amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " ",
  rsquo: "’", lsquo: "‘", rdquo: "”", ldquo: "“",
  mdash: "—", ndash: "–", hellip: "…", bull: "•", middot: "·",
  copy: "©", reg: "®", trade: "™", times: "×", euro: "€",
}

/**
 * Decode character references in ONE pass, so "&amp;lt;" becomes the text
 * "&lt;" rather than a "<" (a sequential replace chain double-decodes).
 * Unknown named entities are left as-is.
 */
export function decodeHtmlEntities(text: string): string {
  return text.replace(/&(#\d+|#[xX][0-9a-fA-F]+|[a-zA-Z][a-zA-Z0-9]*);/g, (whole, ref: string) => {
    // Numeric character references: decimal (&#233;) and hexadecimal (&#xE9;).
    if (ref[0] === "#") {
      return ref[1] === "x" || ref[1] === "X"
        ? numericEntity(parseInt(ref.slice(2), 16))
        : numericEntity(parseInt(ref.slice(1), 10))
    }
    return NAMED_ENTITIES[ref] ?? NAMED_ENTITIES[ref.toLowerCase()] ?? whole
  })
}

/**
 * Characters a reader of the posting never sees but a model reading this
 * output does: C0/C1 controls other than tab, newline and carriage return, the
 * soft hyphen, bidi marks/embeddings/overrides/isolates, zero-width characters
 * and invisible operators, the BOM, variation selectors, and Unicode tag
 * characters (U+E0000-E007F), which can spell out a whole hidden instruction.
 * Listing text is third-party data, and these arrive raw in a portal's JSON or
 * markup as easily as through a numeric entity.
 */
const INVISIBLE_CHARS =
  /[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F-\u009F­؜᠎​-‏‪-‮⁠-⁯︀-️﻿\u{E0000}-\u{E007F}\u{E0100}-\u{E01EF}]/gu

/** Strip INVISIBLE_CHARS from every string in a result, recursively: the CLI's output boundary. */
export function stripInvisible<T>(value: T): T {
  if (typeof value === "string") return value.replace(INVISIBLE_CHARS, "") as T
  if (Array.isArray(value)) return value.map(stripInvisible) as T
  if (value !== null && typeof value === "object" && Object.getPrototypeOf(value) === Object.prototype) {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, stripInvisible(v)])) as T
  }
  return value
}

const VOID_TAGS = new Set(["area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"])

/** Whether an opening tag's attributes keep it from rendering: `hidden`, or an inline style that hides it. */
function isHiddenTag(attrs: string): boolean {
  for (const m of attrs.matchAll(/([^\s"'=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g)) {
    const name = m[1].toLowerCase()
    const value = m[2] ?? m[3] ?? m[4] ?? ""
    if (name === "hidden") return true
    if (name === "style" && /(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden|mso-hide\s*:\s*all)\b/i.test(value)) {
      return true
    }
  }
  return false
}

/**
 * Drop markup a browser never renders - comments (including Word's
 * conditional ones), <script>/<style>/<template> blocks, and elements marked
 * hidden - before tags are stripped. A plain tag strip keeps their text, which
 * hands the model words the posting's reader never saw. CSS-only tricks
 * (off-screen, zero font size) need a renderer and are not caught here.
 */
export function visibleHtml(html: string): string {
  const src = html
    .replace(/<!--[\s\S]*?(?:-->|$)/g, "")
    .replace(/<(script|style|template)\b[^>]*>[\s\S]*?(?:<\/\1\s*>|$)/gi, "")
  // One pass, collecting what is kept: slicing the string per hidden element
  // would make a page full of them quadratic.
  const open = /<([a-zA-Z][a-zA-Z0-9-]*)(\s[^>]*)?>/g
  const kept: string[] = []
  let from = 0
  let m: RegExpExecArray | null
  while ((m = open.exec(src)) !== null) {
    if (!m[2] || !isHiddenTag(m[2])) continue
    const tag = m[1].toLowerCase()
    let end = open.lastIndex
    if (!VOID_TAGS.has(tag) && !m[0].endsWith("/>")) {
      // Skip to the matching close tag, counting nested same-name elements. An
      // unclosed hidden element runs to the end: failing closed drops visible
      // text, failing open would leak the hidden text.
      const same = new RegExp(`<(/?)${tag}\\b[^>]*>`, "gi")
      same.lastIndex = end
      end = src.length
      let depth = 1
      let s: RegExpExecArray | null
      while ((s = same.exec(src)) !== null) {
        if (s[1]) depth--
        else if (!s[0].endsWith("/>")) depth++
        if (depth === 0) {
          end = same.lastIndex
          break
        }
      }
    }
    kept.push(src.slice(from, m.index))
    from = end
    open.lastIndex = end
  }
  kept.push(src.slice(from))
  return kept.join("")
}

/** Visible text of an HTML fragment, one line per block element, entities decoded. */
export function htmlToText(html: string): string {
  // Hidden markup goes before the line split: a hidden element can span the
  // breaks, and cleaning line by line would only see half of it.
  const withBreaks = visibleHtml(html)
    .replace(/\s+/g, " ")
    .replace(/<\s*br\s*\/?>/gi, "\n")
    .replace(/<\s*li\b[^>]*>/gi, "\n- ")
    .replace(/<\/(p|li|ul|ol|div|h\d|tr|blockquote)>/gi, "\n")
  return withBreaks
    .split("\n")
    .map((line) => decodeHtmlEntities(line.replace(/<[^>]+>/g, " ")).replace(/\s+/g, " ").trim())
    .join("\n")
    .replace(/^- \s*$/gm, "")
    .replace(/\n{3,}/g, "\n\n")
    // Consecutive list items read as one list, not as paragraphs.
    .replace(/^(- .*)\n\n+(?=- )/gm, "$1\n")
    .trim()
}

/** Single-line visible text (titles, company names, excerpts). */
export function cleanText(value: unknown): string | null {
  if (typeof value !== "string") return null
  const text = decodeHtmlEntities(visibleHtml(value).replace(/<[^>]+>/g, " ")).replace(/\s+/g, " ").trim()
  return text || null
}

/** Raw job object as the API returns it (fields we read; all optional/defensive). */
export interface ApiJob {
  title?: unknown
  excerpt?: unknown
  companyName?: unknown
  companySlug?: unknown
  employmentType?: unknown
  minSalary?: unknown
  maxSalary?: unknown
  salaryPeriod?: unknown
  seniority?: unknown
  currency?: unknown
  locationRestrictions?: unknown
  timezoneRestrictions?: unknown
  categories?: unknown
  description?: unknown
  pubDate?: unknown
  expiryDate?: unknown
  applicationLink?: unknown
  guid?: unknown
}

export interface JobResult {
  id: string
  title: string
  company: string | null
  location: string | null
  date: string | null
  url: string
  applyUrl: string | null
  employmentType: string | null
  seniority: string[]
  salary: string | null
  locationRestrictions: string[]
  excerpt: string | null
}

export interface JobDetail extends JobResult {
  description: string | null
  timezoneRestrictions: number[]
  categories: string[]
  expiryDate: string | null
  isActive: boolean
}

const HIMALAYAS_HOST = /^(www\.)?himalayas\.app$/i
const SLUG = /^[A-Za-z0-9][A-Za-z0-9._~-]*$/

/**
 * The CLI's job id is "<company>/<job-slug>", read from the job's guid
 * (https://himalayas.app/companies/<company>/jobs/<job-slug>). Accepts that id,
 * a himalayas.app job page URL, or the API's own per-job URL. A URL on any
 * other host - e.g. an employer apply link - is rejected (null), so `detail`
 * never fetches a link that came out of a posting. Host and path go through
 * real URL parsing, so look-alike hosts and userinfo tricks fail too.
 */
export function normalizeId(input: string): string | null {
  const trimmed = input.trim()
  const bare = trimmed.match(/^([^/\s]+)\/([^/\s]+)$/)
  if (bare && !/\./.test(bare[1]) && SLUG.test(bare[1]) && SLUG.test(bare[2])) {
    return `${bare[1]}/${bare[2]}`
  }
  const hasScheme = /^https?:\/\//i.test(trimmed)
  if (!hasScheme && !/^[a-z0-9.-]+\.[a-z]{2,}(\/|$)/i.test(trimmed)) return null
  let parsed: URL
  try {
    parsed = new URL(hasScheme ? trimmed : `https://${trimmed}`)
  } catch {
    return null
  }
  if (!HIMALAYAS_HOST.test(parsed.hostname) || parsed.username || parsed.password) return null
  const m = parsed.pathname.match(/^\/(?:jobs\/api\/)?companies\/([^/]+)\/jobs\/([^/]+)\/?$/)
  if (!m) return null
  const [company, slug] = [decodeURIComponent(m[1]), decodeURIComponent(m[2])]
  return SLUG.test(company) && SLUG.test(slug) ? `${company}/${slug}` : null
}

function strings(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((v): v is string => typeof v === "string") : []
}

function unixToDate(value: unknown): string | null {
  if (typeof value !== "number" || !Number.isFinite(value) || value <= 0) return null
  return new Date(value * 1000).toISOString().slice(0, 10)
}

/**
 * Human-readable location: "Anywhere" when the job lists no country
 * restriction, the countries joined when there are a few, and a capped list
 * ("A, B, ... +N more") when there are many - the full list stays in
 * `locationRestrictions`. Himalayas also restricts by timezone, so "Anywhere"
 * means "no country list", not a guarantee for every country; use `--country`
 * to have the API apply both rules.
 */
export function locationLabel(restrictions: string[], cap = 8): string {
  if (restrictions.length === 0) return "Anywhere"
  if (restrictions.length <= cap) return restrictions.join(", ")
  return `${restrictions.slice(0, cap).join(", ")} … +${restrictions.length - cap} more`
}

function salaryLabel(job: ApiJob): string | null {
  const min = typeof job.minSalary === "number" ? job.minSalary : null
  const max = typeof job.maxSalary === "number" ? job.maxSalary : null
  if (min === null && max === null) return null
  const range = min !== null && max !== null && min !== max ? `${min}–${max}` : String(min ?? max)
  const cur = typeof job.currency === "string" ? `${job.currency} ` : ""
  const period = typeof job.salaryPeriod === "string" ? `/${job.salaryPeriod}` : ""
  return `${cur}${range}${period}`
}

/** Map one API job to the contract's result shape. Returns null when it has no usable guid/title. */
export function toResult(job: ApiJob): JobResult | null {
  const guid = typeof job.guid === "string" ? job.guid : ""
  const id = guid ? normalizeId(guid) : null
  const title = cleanText(job.title)
  if (!id || !title) return null
  const restrictions = strings(job.locationRestrictions)
  return {
    id,
    title,
    company: cleanText(job.companyName),
    location: locationLabel(restrictions),
    date: unixToDate(job.pubDate),
    url: `${BASE_URL}/companies/${id.replace("/", "/jobs/")}`,
    applyUrl: typeof job.applicationLink === "string" ? job.applicationLink : null,
    employmentType: cleanText(job.employmentType),
    seniority: strings(job.seniority),
    salary: salaryLabel(job),
    locationRestrictions: restrictions,
    excerpt: cleanText(job.excerpt),
  }
}

export interface SearchPage {
  total: number | null
  jobs: ApiJob[]
}

/** Read the search response envelope. Each job is mapped independently by the caller. */
export function parseSearchResponse(body: unknown): SearchPage {
  if (!body || typeof body !== "object") throw new Error("Unexpected Himalayas API response shape")
  const b = body as { totalCount?: unknown; jobs?: unknown }
  if (!Array.isArray(b.jobs)) throw new Error("Unexpected Himalayas API response: no jobs array")
  return {
    total: typeof b.totalCount === "number" ? b.totalCount : null,
    jobs: b.jobs.filter((j): j is ApiJob => !!j && typeof j === "object"),
  }
}

/** Map the per-job endpoint's `{ job }` body to a detail record. */
export function parseJobDetail(body: unknown): JobDetail | null {
  const job = body && typeof body === "object" ? (body as { job?: unknown }).job : null
  if (!job || typeof job !== "object") return null
  const base = toResult(job as ApiJob)
  if (!base) return null
  const j = job as ApiJob
  return {
    ...base,
    description: typeof j.description === "string" ? htmlToText(j.description) || null : null,
    timezoneRestrictions: Array.isArray(j.timezoneRestrictions)
      ? j.timezoneRestrictions.filter((v): v is number => typeof v === "number")
      : [],
    categories: strings(j.categories),
    expiryDate: unixToDate(j.expiryDate),
    isActive: true,
  }
}

/** Keep jobs whose pubDate falls within the last `days` days. */
export function withinDays(job: ApiJob, days: number, now = Date.now()): boolean {
  if (typeof job.pubDate !== "number") return false
  return job.pubDate * 1000 >= now - days * 86400000
}
