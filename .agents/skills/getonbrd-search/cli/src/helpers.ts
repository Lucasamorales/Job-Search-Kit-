// Data source: Get on Board's public JSON API (https://www.getonbrd.com/api/v0/,
// documented at /api-doc.html). Search uses the public `search/jobs` endpoint.
// The single-job endpoint (`/api/v0/jobs/{id}`) needs a company API key, so
// `detail` reads the public job page to learn the company, then finds the job
// in that company's public job list (`/api/v0/companies/{id}/jobs`). If the
// job is not listed there (closed, or the list changed), it falls back to the
// job page's own markup.

export const BASE = "https://www.getonbrd.com"
export const SEARCH_URL = `${BASE}/api/v0/search/jobs`
/** Results per API page. The API maximum is 120; 50 keeps a page readable. */
export const PAGE_SIZE = 50
/** Related resources to inline, so one request carries company and location names. */
export const EXPAND = JSON.stringify([
  "company",
  "location_cities",
  "location_regions",
  "location_tenants",
  "modality",
  "seniority",
])

const UA = "Mozilla/5.0 (compatible; getonbrd-cli/1.0)"

export function writeError(error: string, code: string): void {
  process.stderr.write(JSON.stringify({ error, code }) + "\n")
}

/**
 * GET with exponential backoff + jitter on 429/5xx (max 6 retries). Returns
 * null on a 404. Any other non-2xx throws, carrying the API's own `message`
 * when it sent one (e.g. the 422 for a missing filter).
 */
async function fetchWithBackoff(url: string, accept: string): Promise<Response | null> {
  const maxRetries = 6
  let delay = 500
  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    const response = await fetch(url, {
      headers: {
        "User-Agent": UA,
        Accept: accept,
        "Accept-Language": "en-US,en;q=0.9,es;q=0.8",
      },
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
    if (!response.ok) {
      let detail = ""
      try {
        const body = (await response.json()) as { message?: unknown }
        if (typeof body?.message === "string") detail = ` - ${body.message}`
      } catch {
        // Not JSON; the status line is all we can report.
      }
      throw new Error(`Request failed: ${response.status} ${response.statusText}${detail}`)
    }
    return response
  }
  throw new Error("Request failed after max retries")
}

/** Fetch JSON with backoff. Returns null on a 404. */
export async function jsonFetch<T>(url: string): Promise<T | null> {
  const response = await fetchWithBackoff(url, "application/json")
  if (!response) return null
  return (await response.json()) as T
}

/** Fetch HTML with backoff. Returns "" on a 404. */
export async function htmlFetch(url: string): Promise<string> {
  const response = await fetchWithBackoff(url, "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8")
  if (!response) return ""
  return response.text()
}

// ---------------------------------------------------------------------------
// API shapes (only the fields this CLI reads)
// ---------------------------------------------------------------------------

interface Rel {
  id?: string | number
  type?: string
  attributes?: Record<string, unknown>
}

export interface ApiJob {
  id: string
  type?: string
  attributes: Record<string, unknown>
  links?: { public_url?: string }
}

export interface ApiList {
  data?: ApiJob[]
  meta?: { page?: number; per_page?: number; total_pages?: number }
}

export interface JobResult {
  id: string
  title: string
  company: string | null
  location: string | null
  date: string | null
  url: string
  remoteModality: string | null
  seniority: string | null
  modality: string | null
  category: string | null
  salaryMin: number | null
  salaryMax: number | null
  description?: string | null
}

export interface JobDetail extends JobResult {
  description: string | null
  companyUrl: string | null
  perks: string[]
  /** "api" when read from the company job list, "page" when parsed from the job page markup. */
  source: "api" | "page"
}

function str(v: unknown): string | null {
  return typeof v === "string" && v.trim() ? v.trim() : null
}

function num(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null
}

function relList(v: unknown): Rel[] {
  const data = (v as { data?: unknown } | null)?.data
  return Array.isArray(data) ? (data as Rel[]) : []
}

function relOne(v: unknown): Rel | null {
  const data = (v as { data?: unknown } | null)?.data
  return data && typeof data === "object" && !Array.isArray(data) ? (data as Rel) : null
}

function relName(r: Rel | null): string | null {
  return r ? str(r.attributes?.name) : null
}

/** Epoch seconds (the API's published_at) -> YYYY-MM-DD. */
export function epochToDate(v: unknown): string | null {
  const n = typeof v === "number" ? v : typeof v === "string" && /^\d+$/.test(v) ? Number(v) : NaN
  if (!Number.isFinite(n) || n <= 0) return null
  return new Date(n * 1000).toISOString().slice(0, 10)
}

/**
 * Human location from the expanded relations. remote_modality is one of
 * fully_remote (anywhere), remote_local (remote, but only from the listed
 * countries/regions), hybrid, or an on-site value.
 */
export function locationOf(a: Record<string, unknown>): string | null {
  const cities = relList(a.location_cities)
    .map((c) => [str(c.attributes?.name), str(c.attributes?.country)].filter(Boolean).join(", "))
    .filter(Boolean)
  const zones = [...relList(a.location_regions), ...relList(a.location_tenants)]
    .map((z) => str(z.attributes?.name))
    .filter((z): z is string => !!z)
  const mod = str(a.remote_modality)
  const parts: string[] = []
  if (cities.length) parts.push(cities.join(" / "))
  if (mod === "fully_remote") parts.push("Remote (anywhere)")
  else if (mod === "remote_local") parts.push(zones.length ? `Remote (${zones.join(", ")})` : "Remote (local)")
  else if (mod === "hybrid") parts.push("Hybrid")
  if (!parts.length) {
    const countries = Array.isArray(a.countries) ? a.countries.filter((c) => typeof c === "string" && c) : []
    if (countries.length) parts.push(countries.join(", "))
  }
  return parts.join(" · ") || null
}

/** Normalise one API job into the portal-contract result shape. */
export function parseJob(job: ApiJob, withDescription = false): JobResult {
  const a = job.attributes ?? {}
  const company = relOne(a.company)
  const result: JobResult = {
    id: job.id,
    title: clean(String(a.title ?? "")) || "(untitled)",
    company: relName(company),
    location: locationOf(a),
    date: epochToDate(a.published_at),
    url: publicUrl(job),
    remoteModality: str(a.remote_modality),
    seniority: relName(relOne(a.seniority)),
    modality: relName(relOne(a.modality)),
    category: str(a.category_name),
    salaryMin: num(a.min_salary),
    salaryMax: num(a.max_salary),
  }
  if (withDescription) result.description = descriptionOf(a)
  return result
}

/** The job's public page, rebuilt from the slug unless the API's link is on the portal host. */
function publicUrl(job: ApiJob): string {
  const link = job.links?.public_url
  if (typeof link === "string") {
    try {
      const u = new URL(link)
      if (u.protocol === "https:" && GETONBRD_HOST.test(u.hostname)) return u.toString()
    } catch {
      // fall through to the rebuilt URL
    }
  }
  return `${BASE}/jobs/${encodeURIComponent(job.id)}`
}

/**
 * The posting text as the job page orders it: intro (projects), functions,
 * requirements (description), nice-to-haves (desirable), conditions (benefits).
 * Each section is HTML in the API; headlines are plain text.
 */
export function descriptionOf(a: Record<string, unknown>): string | null {
  const sections: Array<[unknown, unknown]> = [
    [null, a.projects],
    [a.functions_headline, a.functions],
    [a.description_headline, a.description],
    [a.desirable_headline, a.desirable],
    [a.benefits_headline, a.benefits],
  ]
  const out: string[] = []
  for (const [head, body] of sections) {
    const text = typeof body === "string" ? htmlToText(body) : ""
    if (!text) continue
    const h = typeof head === "string" ? clean(head) : ""
    out.push(h ? `${h}\n${text}` : text)
  }
  return out.join("\n\n") || null
}

// ---------------------------------------------------------------------------
// Detail input + job page parsing
// ---------------------------------------------------------------------------

export const GETONBRD_HOST = /(^|\.)getonbrd\.com$/i
const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/i
const JOB_PATH_PREFIX = new Set(["jobs", "empleos", "trabajos", "vagas"])

/**
 * Accept a job slug (the `id` search returns) or a job URL on getonbrd.com
 * (`/jobs/<slug>` or `/jobs/<category>/<slug>`, also the Spanish/Portuguese
 * prefixes). A URL on any other host is rejected, so an employer's apply link
 * never resolves to some unrelated Get on Board posting.
 */
export function normalizeId(input: string): string | null {
  const trimmed = input.trim()
  if (SLUG.test(trimmed)) return trimmed.toLowerCase()
  const hasScheme = /^https?:\/\//i.test(trimmed)
  if (!hasScheme && !/^[a-z0-9.-]+\.[a-z]{2,}(\/|$)/i.test(trimmed)) return null
  let parsed: URL
  try {
    parsed = new URL(hasScheme ? trimmed : `https://${trimmed}`)
  } catch {
    return null
  }
  if (!GETONBRD_HOST.test(parsed.hostname)) return null
  const segs = parsed.pathname.split("/").filter(Boolean)
  if (segs.length < 2 || segs.length > 3 || !JOB_PATH_PREFIX.has(segs[0].toLowerCase())) return null
  const slug = segs[segs.length - 1]
  return SLUG.test(slug) ? slug.toLowerCase() : null
}

/** The company id the job page links to (`/companies/<id>`), skipping action links. */
export function companyIdFromPage(html: string): string | null {
  const org = html.match(/itemprop="hiringOrganization"[\s\S]{0,3000}/)
  for (const scope of [org?.[0] ?? "", html]) {
    for (const m of scope.matchAll(/href="(?:https:\/\/www\.getonbrd\.com)?\/companies\/([a-z0-9-]+)"/gi)) {
      if (m[1].toLowerCase() !== "signup") return m[1].toLowerCase()
    }
  }
  return null
}

/**
 * Class names the page's own inline <style> blocks hide (display:none,
 * visibility:hidden, or pushed off-screen with a 100%/-9999px offset). The
 * job body carries per-request randomised classes styled this way - e.g. an
 * "Apply only from getonbrd.com." watermark - which a tag strip would
 * otherwise surface as posting text. `hide`/`fake-hidden` are the site's
 * stylesheet utility classes for the same purpose.
 */
export function hiddenClasses(html: string): Set<string> {
  const hidden = new Set(["hide", "fake-hidden"])
  for (const style of html.matchAll(/<style\b[^>]*>([\s\S]*?)<\/style\s*>/gi)) {
    for (const rule of style[1].matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
      const decl = rule[2]
      const hides =
        /display\s*:\s*none|visibility\s*:\s*hidden/i.test(decl) ||
        (/position\s*:\s*(?:fixed|absolute)/i.test(decl) &&
          /(?:top|left)\s*:\s*(?:100%|-\d{3,}px)/i.test(decl))
      if (!hides) continue
      for (const sel of rule[1].split(",")) {
        const m = sel.trim().match(/^\.([a-zA-Z_][\w-]*)$/)
        if (m) hidden.add(m[1])
      }
    }
  }
  return hidden
}

/** Mark elements carrying a hidden class with the `hidden` attribute, so visibleHtml drops them. */
export function markHiddenClasses(html: string, classes: Set<string>): string {
  return html.replace(/<([a-zA-Z][\w-]*)(\s[^>]*?\bclass\s*=\s*"([^"]*)"[^>]*)>/g, (m, tag, attrs, cls) =>
    String(cls).split(/\s+/).some((c: string) => classes.has(c)) ? `<${tag} hidden${attrs}>` : m,
  )
}

/** Parse the public job page (fallback when the company job list does not carry the job). */
export function parseJobPage(html: string, slug: string): JobDetail {
  const page = markHiddenClasses(html, hiddenClasses(html))
  const title = html.match(/itemprop="title"[^>]*>([\s\S]*?)<\/span>/i)?.[1]
  const org = html.match(/itemprop="hiringOrganization"[\s\S]*?itemprop="name"[^>]*>([\s\S]*?)<\//i)?.[1]
  const time = html.match(/<time\b[^>]*itemprop="datePosted"[^>]*>/i)?.[0]
  const posted = time?.match(/datetime="(\d{4}-\d{2}-\d{2})/)?.[1] ?? null
  const locality = html.match(/<meta\b[^>]*content="([^"]*)"[^>]*itemprop="addressLocality"/i)?.[1]
  const country = html.match(/<meta\b[^>]*content="([^"]*)"[^>]*itemprop="addressCountry"/i)?.[1]
  const location = [locality, country].map((v) => (v ? decodeHtmlEntities(v).trim() : "")).filter(Boolean).join(", ")
  const companyId = companyIdFromPage(html)
  const body = extractDiv(page, /id="job-body"/)
  const canonical = html.match(/<meta\b[^>]*content="([^"]+)"[^>]*property="og:url"/i)?.[1]
  return {
    id: slug,
    title: title ? clean(title) : "(untitled)",
    company: org ? clean(org) || null : null,
    location: location || null,
    date: posted,
    url: canonical && canonical.startsWith(`${BASE}/`) ? decodeHtmlEntities(canonical) : `${BASE}/jobs/${slug}`,
    remoteModality: null,
    seniority: null,
    modality: null,
    category: null,
    salaryMin: null,
    salaryMax: null,
    description: body ? htmlToText(body) || null : null,
    companyUrl: companyId ? `${BASE}/companies/${companyId}` : null,
    perks: [],
    source: "page",
  }
}

/** Build the full detail from an API job record. */
export function detailFromApi(job: ApiJob): JobDetail {
  const base = parseJob(job, true)
  const a = job.attributes ?? {}
  const company = relOne(a.company)
  const perks = Array.isArray(a.perks) ? a.perks.filter((p): p is string => typeof p === "string") : []
  return {
    ...base,
    description: base.description ?? null,
    companyUrl: company?.id ? `${BASE}/companies/${encodeURIComponent(String(company.id))}` : null,
    perks,
    source: "api",
  }
}

// ---------------------------------------------------------------------------
// HTML -> text (shared conventions with linkedin-search/cli/src/helpers.ts)
// ---------------------------------------------------------------------------

/**
 * Inner HTML of the first <div> whose opening tag matches `attr`, tracking
 * nested <div> depth so the matching close tag is found.
 */
export function extractDiv(html: string, attr: RegExp): string | null {
  const openRe = new RegExp(`<div\\b[^>]*${attr.source}[^>]*>`, "i")
  const open = openRe.exec(html)
  if (!open) return null
  let i = open.index + open[0].length
  let depth = 1
  while (depth > 0 && i < html.length) {
    const nextOpen = html.slice(i).search(/<div\b/i)
    const nextClose = html.indexOf("</div>", i)
    if (nextClose === -1) return null
    if (nextOpen !== -1 && i + nextOpen < nextClose) {
      depth++
      i = i + nextOpen + 4
    } else {
      depth--
      i = nextClose + 6
    }
  }
  return html.slice(open.index + open[0].length, i - 6)
}

/** HTML fragment -> readable text: block breaks become newlines, list items become "- " lines. */
export function htmlToText(html: string): string {
  // Hidden markup goes before the line split: a hidden element can span the
  // breaks, and cleaning line by line would only see half of it.
  const withBreaks = visibleHtml(html)
    .replace(/\s+/g, " ")
    .replace(/<\s*br\s*\/?>/gi, "\n")
    .replace(/<li\b[^>]*>/gi, "\n- ")
    .replace(/<(h\d|p)\b[^>]*>/gi, "\n")
    .replace(/<\/(p|ul|ol|div|h\d|section|article|blockquote|tr)>/gi, "\n")
  return withBreaks
    .split("\n")
    .map(clean)
    .filter((l) => l !== "-")
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim()
}

/**
 * Convert a Unicode code point to a string. Uses `fromCodePoint` (not
 * `fromCharCode`) so supplementary-plane code points (e.g. emoji, U+1F600)
 * decode correctly, and drops out-of-range values instead of throwing.
 */
function numericEntity(cp: number): string {
  return cp >= 0 && cp <= 0x10ffff ? String.fromCodePoint(cp) : ""
}

export function decodeHtmlEntities(text: string): string {
  return text
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&apos;/g, "'")
    .replace(/&mdash;/g, "—")
    .replace(/&ndash;/g, "–")
    // Numeric character references: decimal (&#233;) and hexadecimal (&#xE9;).
    .replace(/&#(\d+);/g, (_, dec) => numericEntity(parseInt(dec, 10)))
    .replace(/&#[xX]([0-9a-fA-F]+);/g, (_, hex) => numericEntity(parseInt(hex, 16)))
    .replace(/&nbsp;/g, " ")
}

/**
 * Characters a reader of the posting never sees but a model reading this
 * output does: C0/C1 controls other than tab, newline and carriage return, the
 * soft hyphen, bidi marks/embeddings/overrides/isolates, zero-width characters
 * and invisible operators, the BOM, variation selectors, and Unicode tag
 * characters (U+E0000-E007F), which can spell out a whole hidden instruction.
 * Listing text is third-party data, and these arrive raw in a portal's JSON or
 * markup as easily as through a numeric entity. (Copied from linkedin-search.)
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

function stripTags(html: string): string {
  return visibleHtml(html).replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim()
}

export function clean(html: string): string {
  return decodeHtmlEntities(stripTags(html))
}
