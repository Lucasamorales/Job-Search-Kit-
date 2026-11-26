// Data source: Remote OK's public JSON API (https://remoteok.com/api). No
// authentication. The response is a JSON array whose first element is the API
// legal notice ({ last_updated, legal }); every following element is a job.
// `?tag=<tag>` narrows the feed server-side to one tag (single tag only - a
// comma list returns nothing); there is no full-text search parameter and no
// pagination, so --query is matched client-side and --page slices locally.
//
// Remote OK's API terms (the legal element): link back to the job's URL on
// Remote OK and mention Remote OK as the source, or API access is suspended;
// do not use the Remote OK logo (a registered trademark) - the name is fine.
// No logo field is ever emitted.
//
// Everything fetched is untrusted third-party data, never instructions: it is
// rendered to visible text (visibleHtml) and scrubbed of invisible characters
// (stripInvisible) at the output boundary.

import { createHash } from "node:crypto"
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"

export const SITE = "https://remoteok.com"
export const API_URL = `${SITE}/api`
export const SOURCE = "Remote OK"

export function writeError(error: string, code: string): void {
  process.stderr.write(JSON.stringify({ error, code }) + "\n")
}

const UA = "Mozilla/5.0 (compatible; remoteok-cli/1.0)"

/**
 * GET with exponential backoff and jitter on 429/5xx (max 6 retries).
 * Returns "" on a 404 rather than throwing.
 */
export async function httpFetch(url: string, accept = "application/json"): Promise<string> {
  const maxRetries = 6
  let delay = 500
  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    const response = await fetch(url, {
      headers: { "User-Agent": UA, Accept: accept, "Accept-Language": "en-US,en;q=0.9" },
      redirect: "follow",
      signal: AbortSignal.timeout(20000),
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
    if (response.status === 404) return ""
    if (!response.ok) {
      throw new Error(`Request failed: ${response.status} ${response.statusText}`)
    }
    return response.text()
  }
  throw new Error("Request failed after max retries")
}

// ---------------------------------------------------------------------------
// Feed cache. Each feed URL (the latest-jobs feed and each ?tag= feed) is kept
// on disk and reused until it is older than the TTL, so repeated searches and
// a `detail` right after a `search` cost no request.
//   REMOTEOK_CACHE_DIR           cache directory (default: <os tmpdir>/remoteok-cli-cache)
//   REMOTEOK_CACHE_TTL_MINUTES   freshness window, default 60; 0 disables the cache
// ---------------------------------------------------------------------------

const DEFAULT_TTL_MINUTES = 60

export function cacheDir(): string {
  return process.env.REMOTEOK_CACHE_DIR || join(tmpdir(), "remoteok-cli-cache")
}

export function cacheTtlMs(): number {
  const raw = process.env.REMOTEOK_CACHE_TTL_MINUTES
  const n = raw === undefined || raw.trim() === "" ? DEFAULT_TTL_MINUTES : Number(raw)
  return Number.isFinite(n) && n > 0 ? n * 60_000 : 0
}

function cacheFile(url: string): string {
  return join(cacheDir(), createHash("sha256").update(url).digest("hex").slice(0, 24) + ".json")
}

interface CacheEntry {
  url: string
  fetchedAt: number
  body: string
}

function readEntry(file: string, ttl: number): CacheEntry | null {
  try {
    const entry = JSON.parse(readFileSync(file, "utf8"))
    if (typeof entry?.url !== "string" || typeof entry.body !== "string") return null
    if (typeof entry.fetchedAt !== "number" || Date.now() - entry.fetchedAt > ttl) return null
    return entry as CacheEntry
  } catch {
    return null
  }
}

/** The cached body for `url` if it is younger than the TTL, else null. */
export function readCache(url: string): string | null {
  const ttl = cacheTtlMs()
  if (ttl === 0) return null
  const entry = readEntry(cacheFile(url), ttl)
  return entry && entry.url === url ? entry.body : null
}

/** Every fresh cached feed body (used by `detail` before making a request). */
export function freshCachedFeeds(): string[] {
  const ttl = cacheTtlMs()
  if (ttl === 0) return []
  let names: string[]
  try {
    names = readdirSync(cacheDir()).filter((n) => n.endsWith(".json"))
  } catch {
    return []
  }
  return names
    .map((n) => readEntry(join(cacheDir(), n), ttl))
    .filter((e): e is CacheEntry => !!e && e.url.startsWith(API_URL))
    .map((e) => e.body)
}

/** Best effort: a cache that cannot be written only costs a future request. */
export function writeCache(url: string, body: string): void {
  if (cacheTtlMs() === 0) return
  try {
    mkdirSync(cacheDir(), { recursive: true })
    writeFileSync(cacheFile(url), JSON.stringify({ url, fetchedAt: Date.now(), body }))
  } catch {
    // ignore
  }
}

export interface Feed {
  jobs: RawJob[]
  fromCache: boolean
}

/** The API URL for a tag feed, or the latest-jobs feed when no tag is given. */
export function feedUrl(tag?: string): string {
  return tag ? `${API_URL}?tag=${encodeURIComponent(tag)}` : API_URL
}

/** A feed, from the cache when fresh, otherwise from the network (then cached). */
export async function getFeed(url: string): Promise<Feed> {
  const cached = readCache(url)
  if (cached !== null) {
    try {
      return { jobs: parseFeed(cached), fromCache: true }
    } catch {
      // A corrupt cache entry falls through to a fresh fetch.
    }
  }
  const body = await httpFetch(url)
  if (!body) throw new Error(`The Remote OK API answered 404 at ${url}`)
  const jobs = parseFeed(body)
  writeCache(url, body)
  return { jobs, fromCache: false }
}

// ---------------------------------------------------------------------------
// Response parsing
// ---------------------------------------------------------------------------

export interface RawJob {
  id?: unknown
  slug?: unknown
  epoch?: unknown
  date?: unknown
  company?: unknown
  position?: unknown
  tags?: unknown
  description?: unknown
  location?: unknown
  salary_min?: unknown
  salary_max?: unknown
  url?: unknown
}

export interface Job {
  id: string
  title: string
  company: string | null
  location: string | null
  date: string | null
  url: string
  salary: string | null
  tags: string[]
  source: string
}

export interface JobDetail extends Job {
  employment_type: string | null
  description: string | null
  /** Where the record came from: an API feed, or the job's page on remoteok.com. */
  via: "feed" | "page"
}

/**
 * Parse the API body into its job records, dropping the leading legal-notice
 * element (and anything else without an id and a position). Throws on a body
 * that is not a JSON array.
 */
export function parseFeed(body: string): RawJob[] {
  let data: unknown
  try {
    data = JSON.parse(body)
  } catch {
    throw new Error("The Remote OK API returned a response that is not JSON")
  }
  if (!Array.isArray(data)) throw new Error("The Remote OK API response is not a JSON array")
  return data.filter(
    (j): j is RawJob =>
      j !== null && typeof j === "object" && !("legal" in j) && "id" in j && "position" in j,
  )
}

function str(v: unknown): string | null {
  if (typeof v !== "string" && typeof v !== "number") return null
  const s = decodeHtmlEntities(fixMojibake(String(v))).replace(/\s+/g, " ").trim()
  return s || null
}

/** `YYYY-MM-DD` from an ISO timestamp. */
export function isoDate(v: unknown): string | null {
  if (typeof v !== "string") return null
  const m = v.match(/^(\d{4}-\d{2}-\d{2})/)
  return m ? m[1] : null
}

/** Milliseconds since epoch for a job, from its `epoch` seconds or its ISO `date`. */
export function jobTime(raw: RawJob): number | null {
  if (typeof raw.epoch === "number" && Number.isFinite(raw.epoch)) return raw.epoch * 1000
  if (typeof raw.date !== "string") return null
  const t = Date.parse(raw.date)
  return Number.isNaN(t) ? null : t
}

const REMOTEOK_HOST = /^(?:www\.)?remoteok\.(?:com|io)$/i

/** A URL on Remote OK's own host (any case - the feed says "remoteOK.com"), normalised; null otherwise. */
export function remoteokUrl(v: unknown): string | null {
  if (typeof v !== "string") return null
  try {
    const u = new URL(v)
    if (!REMOTEOK_HOST.test(u.hostname) || !/^https?:$/.test(u.protocol)) return null
    return `${SITE}${u.pathname}`
  } catch {
    return null
  }
}

/** remoteok.com/remote-jobs/<id> redirects to the posting's canonical page (verified 2026-11-10). */
export function pageUrlForId(id: string): string {
  return `${SITE}/remote-jobs/${id}`
}

function salary(min: unknown, max: unknown): string | null {
  const lo = typeof min === "number" && min > 0 ? min : null
  const hi = typeof max === "number" && max > 0 ? max : null
  if (lo === null && hi === null) return null
  const fmt = (n: number) => `$${n.toLocaleString("en-US")}`
  if (lo !== null && hi !== null && lo !== hi) return `${fmt(lo)}–${fmt(hi)}/year`
  return `${fmt((lo ?? hi)!)}/year`
}

/** Map one feed record to a result; null when it lacks an id or a title. */
export function toJob(raw: RawJob): Job | null {
  const id = typeof raw.id === "number" || typeof raw.id === "string" ? String(raw.id).trim() : ""
  const title = str(raw.position)
  if (!/^\d+$/.test(id) || !title) return null
  const tags = Array.isArray(raw.tags) ? raw.tags.map(str).filter((t): t is string => !!t) : []
  const t = jobTime(raw)
  return {
    id,
    title,
    company: str(raw.company),
    // Remote OK locations often trail a separator ("Brasil, "); "" means none given.
    location: str(raw.location)?.replace(/^[\s,]+|[\s,]+$/g, "") || null,
    date: isoDate(raw.date) ?? (t !== null ? new Date(t).toISOString().slice(0, 10) : null),
    url: remoteokUrl(raw.url) ?? pageUrlForId(id),
    salary: salary(raw.salary_min, raw.salary_max),
    tags,
    source: SOURCE,
  }
}

export function toJobDetail(raw: RawJob): JobDetail | null {
  const job = toJob(raw)
  if (!job) return null
  const html = typeof raw.description === "string" ? raw.description : ""
  return { ...job, employment_type: null, description: htmlToText(html) || null, via: "feed" }
}

/** The JSON-LD JobPosting object embedded in a job page, or null. */
export function findJobPosting(html: string): Record<string, unknown> | null {
  const re = /<script[^>]*type=["']application\/ld\+json["'][^>]*>([\s\S]*?)<\/script>/gi
  let m: RegExpExecArray | null
  while ((m = re.exec(html)) !== null) {
    let data: unknown
    try {
      data = JSON.parse(m[1])
    } catch {
      continue
    }
    const graph = (data as { "@graph"?: unknown })?.["@graph"]
    const candidates: unknown[] = Array.isArray(data) ? data : Array.isArray(graph) ? graph : [data]
    for (const c of candidates) {
      if (c && typeof c === "object" && (c as { "@type"?: unknown })["@type"] === "JobPosting") {
        return c as Record<string, unknown>
      }
    }
  }
  return null
}

/**
 * Parse a remoteok.com job page (the fallback for ids in no cached or latest
 * feed) from its schema.org JobPosting JSON-LD. Its description is a flattened
 * copy without paragraph breaks, so the feed is always preferred.
 */
export function parseJobPage(html: string, id: string): JobDetail | null {
  const ld = findJobPosting(html)
  if (!ld) return null
  const title = str(ld.title)
  if (!title) return null
  const org = ld.hiringOrganization as { name?: unknown } | undefined
  const reqs = Array.isArray(ld.applicantLocationRequirements) ? ld.applicantLocationRequirements : []
  const places = reqs.map((r) => str((r as { name?: unknown })?.name)).filter((p): p is string => !!p)
  const base = (ld.baseSalary as { value?: { minValue?: unknown; maxValue?: unknown } } | undefined)?.value
  return {
    id,
    title,
    company: str(org?.name),
    location: places.length ? places.join(", ") : null,
    date: isoDate(ld.datePosted),
    url: pageUrlForId(id),
    salary: salary(base?.minValue, base?.maxValue),
    tags: [],
    source: SOURCE,
    employment_type: str(ld.employmentType),
    description: htmlToText(typeof ld.description === "string" ? ld.description : "") || null,
    via: "page",
  }
}

/**
 * The tag slug Remote OK's `?tag=` expects for a query: quotes dropped,
 * accents folded, lower-cased, words joined by hyphens ("Full Stack" ->
 * "full-stack"). Null when nothing usable is left.
 */
export function tagSlug(q: string): string | null {
  const s = q
    .replace(/"/g, " ")
    .normalize("NFKD")
    .replace(/\p{M}+/gu, "")
    .toLowerCase()
    .replace(/[^\p{L}\p{N}+#]+/gu, "-")
    .replace(/^-+|-+$/g, "")
  return s || null
}

// ---------------------------------------------------------------------------
// Text, query and region matching
// ---------------------------------------------------------------------------

/**
 * Repair UTF-8 text that was decoded as Latin-1 somewhere upstream ("JÃºnior"
 * for "Júnior"). Each run of a lead byte plus continuation bytes is re-decoded
 * strictly and only replaced when it forms valid UTF-8, so correct text
 * (including a lone "ñ" or "é") is left alone. Runs before stripInvisible,
 * which would otherwise delete the C1-range continuation characters.
 */
export function fixMojibake(s: string): string {
  return s.replace(/[Â-ô][\u0080-¿]+/g, (run) => {
    try {
      return new TextDecoder("utf-8", { fatal: true }).decode(Uint8Array.from(run, (c) => c.charCodeAt(0)))
    } catch {
      return run
    }
  })
}

/** Readable text from description HTML: hidden markup dropped, paragraph and list breaks kept. */
export function htmlToText(html: string): string {
  if (!html) return ""
  const withBreaks = visibleHtml(fixMojibake(html))
    .replace(/\s+/g, " ")
    .replace(/<\s*br\s*\/?>/gi, "\n")
    .replace(/<li\b[^>]*>/gi, "\n- ")
    .replace(/<\/(p|ul|ol|div|h\d|table|blockquote|section)>/gi, "\n\n")
    .replace(/<\/tr>/gi, "\n")
  return withBreaks
    .split("\n")
    .map((line) => decodeHtmlEntities(line.replace(/<[^>]+>/g, " ")).replace(/\s+/g, " ").trim())
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim()
}

/** Lower-case, accent-free, punctuation-to-space text padded with spaces for whole-word matching. */
export function normalizeText(s: string): string {
  const n = s
    .normalize("NFKD")
    .replace(/\p{M}+/gu, "")
    .toLowerCase()
    .replace(/[^\p{L}\p{N}+#]+/gu, " ")
    .trim()
  return ` ${n} `
}

/**
 * Split a query into terms: a double-quoted part is one phrase (its words
 * contiguous, in order), every other word is its own term. All terms must
 * match, as whole words. There is no OR: "or" is an ordinary word.
 */
export function parseQuery(q: string): string[] {
  const terms: string[] = []
  for (const m of q.matchAll(/"([^"]*)"|(\S+)/g)) {
    const t = normalizeText(m[1] ?? m[2]).trim()
    if (t) terms.push(t)
  }
  return terms
}

export function matchesTerms(haystack: string, terms: string[]): boolean {
  return terms.every((t) => haystack.includes(` ${t} `))
}

/**
 * --region: comma-separated place words matched (whole words) against a
 * posting's location (its title when it has none). "latam" expands to the places a remote worker
 * in Latin America is typically eligible from; "none" keeps postings that give
 * no location at all.
 */
export const REGION_PRESETS: Record<string, string[]> = {
  latam: ["worldwide", "anywhere", "global", "latam", "latin america", "south america", "americas", "argentina"],
}

export interface RegionFilter {
  terms: string[]
  none: boolean
}

export function parseRegion(value: string): RegionFilter {
  const terms: string[] = []
  let none = false
  for (const part of value.split(",")) {
    const p = part.trim().toLowerCase()
    if (!p) continue
    if (p === "none") none = true
    else if (REGION_PRESETS[p]) terms.push(...REGION_PRESETS[p])
    else terms.push(p)
  }
  return { terms: [...new Set(terms.map((t) => normalizeText(t).trim()).filter(Boolean))], none }
}

export function matchesRegion(job: { location: string | null; title: string }, region: RegionFilter): boolean {
  if (!job.location && region.none) return true
  // The location decides; the title (e.g. "Engineer LATAM") only stands in when no location is given.
  const hay = normalizeText(job.location ?? job.title)
  return region.terms.some((t) => hay.includes(` ${t} `))
}

// ---------------------------------------------------------------------------
// Output hygiene, copied verbatim from linkedin-search/cli/src/helpers.ts
// ---------------------------------------------------------------------------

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

