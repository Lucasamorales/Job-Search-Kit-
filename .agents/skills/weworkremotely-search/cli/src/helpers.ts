// Data source: We Work Remotely's public RSS feeds (search) and public job pages
// (detail). No authentication. RSS is parsed with regex - one <item> at a time,
// so one malformed item cannot break the rest - and job pages with a
// depth-aware <div> extractor, like linkedin-search. Zero runtime dependencies.
//
// The feeds have no query parameter: --query, --region, --jobage and --page are
// applied client-side over the items the selected feeds return.
//
// Everything fetched is third-party data: it goes through visibleHtml and
// stripInvisible before any output format sees it.

export const BASE_URL = "https://weworkremotely.com"

/** --category values -> feed path. `dev` and `all` are aliases (see CATEGORY_ALIASES). */
export const FEEDS: Record<string, string> = {
  all: "/remote-jobs.rss",
  programming: "/categories/remote-programming-jobs.rss",
  "full-stack": "/categories/remote-full-stack-programming-jobs.rss",
  "back-end": "/categories/remote-back-end-programming-jobs.rss",
  "front-end": "/categories/remote-front-end-programming-jobs.rss",
  devops: "/categories/remote-devops-sysadmin-jobs.rss",
  design: "/categories/remote-design-jobs.rss",
  product: "/categories/remote-product-jobs.rss",
  "customer-support": "/categories/remote-customer-support-jobs.rss",
  "sales-marketing": "/categories/remote-sales-and-marketing-jobs.rss",
  "management-finance": "/categories/remote-management-and-finance-jobs.rss",
  other: "/categories/all-other-remote-jobs.rss",
}

export const CATEGORY_ALIASES: Record<string, string[]> = {
  dev: ["programming", "full-stack", "back-end", "front-end", "devops"],
}

export const DEFAULT_CATEGORY = "dev"

/** Expand a comma-separated --category value into feed keys (deduplicated). Throws on an unknown name. */
export function resolveCategories(raw: string): string[] {
  const out: string[] = []
  for (const part of raw.split(",").map((s) => s.trim().toLowerCase()).filter(Boolean)) {
    const keys = CATEGORY_ALIASES[part] ?? [part]
    for (const key of keys) {
      if (!(key in FEEDS)) {
        throw new Error(
          `unknown category "${part}" - use one or more of: ${[...Object.keys(CATEGORY_ALIASES), ...Object.keys(FEEDS)].join(", ")}`,
        )
      }
      if (!out.includes(key)) out.push(key)
    }
  }
  if (out.length === 0) throw new Error("--category requires at least one category")
  return out
}

export function writeError(error: string, code: string): void {
  process.stderr.write(JSON.stringify({ error, code }) + "\n")
}

const UA = "Mozilla/5.0 (compatible; weworkremotely-cli/1.0)"

/** Fetch text with exponential backoff + jitter on 429/5xx (max 6 retries). Returns "" on a 404. */
export async function textFetch(url: string, accept = "application/rss+xml, application/xml;q=0.9, */*;q=0.8"): Promise<string> {
  return (await fetchPage(url, accept)).text
}

/**
 * textFetch plus the final URL after redirects. A removed job page answers
 * 301 to the homepage rather than 404, so `detail` checks where it landed.
 */
export async function fetchPage(url: string, accept: string): Promise<{ text: string; finalUrl: string }> {
  const maxRetries = 6
  let delay = 500
  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    const response = await fetch(url, {
      headers: { "User-Agent": UA, Accept: accept },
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
    const finalUrl = response.url || url
    if (response.status === 404) return { text: "", finalUrl }
    if (!response.ok) {
      throw new Error(`Request failed: ${response.status} ${response.statusText}`)
    }
    return { text: await response.text(), finalUrl }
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

/**
 * Extract the inner HTML of a <div> identified by a CSS class name, correctly
 * handling nested <div> elements by tracking tag depth.
 */
export function extractDivContent(html: string, className: string): string | null {
  const escaped = className.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const openRe = new RegExp(`<div[^>]*class="[^"]*${escaped}[^"]*"[^>]*>`, 'i')
  const open = openRe.exec(html)
  if (!open) return null

  let i = open.index + open[0].length
  let depth = 1

  while (depth > 0 && i < html.length) {
    const nextOpen = html.indexOf('<div', i)
    const nextClose = html.indexOf('</div>', i)

    if (nextClose === -1) return null

    if (nextOpen !== -1 && nextOpen < nextClose) {
      depth++
      i = nextOpen + 4
    } else {
      depth--
      i = nextClose + 6
    }
  }

  return html.slice(open.index + open[0].length, i - 6)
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

/** Single-line visible text (titles, company names). */
export function cleanText(value: string | null | undefined): string | null {
  if (!value) return null
  const text = decodeHtmlEntities(visibleHtml(value).replace(/<[^>]+>/g, " ")).replace(/\s+/g, " ").trim()
  return text || null
}

// ---------------------------------------------------------------------------
// RSS

/**
 * Text content of the first <tag> in an RSS item, with the XML layer removed:
 * CDATA is taken verbatim, anything else has its character references decoded
 * once. WWR's <description> is XML-escaped HTML, so this yields HTML that still
 * needs visibleHtml + tag stripping (htmlToText) - never strip before this
 * unescape, or the hidden markup is invisible to visibleHtml and leaks.
 */
export function rssField(item: string, tag: string): string | null {
  const m = item.match(new RegExp(`<${tag}(?:\\s[^>]*)?>([\\s\\S]*?)</${tag}>`, "i"))
  if (!m) return null
  const raw = m[1].trim()
  const cdata = raw.match(/^<!\[CDATA\[([\s\S]*?)\]\]>$/)
  const text = cdata ? cdata[1] : decodeHtmlEntities(raw)
  return text.trim() || null
}

export interface FeedItem {
  id: string
  title: string
  company: string | null
  location: string | null
  date: string | null
  url: string
  category: string | null
  type: string | null
  skills: string | null
  /** Epoch ms of pubDate, for sorting and --jobage (not output). */
  timestamp: number | null
  /** Visible description text (not output in search; used by --query). */
  descriptionText: string
}

export interface JobResult {
  id: string
  title: string
  company: string | null
  location: string | null
  date: string | null
  url: string
  category: string | null
  type: string | null
  skills: string | null
}

export function toResult(item: FeedItem): JobResult {
  const { id, title, company, location, date, url, category, type, skills } = item
  return { id, title, company, location, date, url, category, type, skills }
}

const WWR_HOST = /^(www\.)?weworkremotely\.com$/i
const SLUG = /^[a-z0-9][a-z0-9-]*$/i

/**
 * The CLI's job id is the posting slug from /remote-jobs/<slug>. Accepts the
 * slug or a weworkremotely.com job URL; any other host (e.g. an apply link
 * from a description) is rejected (null), so `detail` never fetches a link
 * that came out of a posting. Host and path go through real URL parsing.
 */
export function normalizeId(input: string): string | null {
  const trimmed = input.trim()
  if (SLUG.test(trimmed) && trimmed.includes("-")) return trimmed.toLowerCase()
  const hasScheme = /^https?:\/\//i.test(trimmed)
  if (!hasScheme && !/^[a-z0-9.-]+\.[a-z]{2,}(\/|$)/i.test(trimmed)) return null
  let parsed: URL
  try {
    parsed = new URL(hasScheme ? trimmed : `https://${trimmed}`)
  } catch {
    return null
  }
  if (!WWR_HOST.test(parsed.hostname) || parsed.username || parsed.password) return null
  const m = parsed.pathname.match(/^\/remote-jobs\/([^/]+)\/?$/)
  if (!m) return null
  const slug = decodeURIComponent(m[1])
  return SLUG.test(slug) ? slug.toLowerCase() : null
}

function rfc822ToTimestamp(value: string | null): number | null {
  if (!value) return null
  const t = Date.parse(value)
  return Number.isFinite(t) ? t : null
}

/** "Company: Role" -> [company, role]; split on the first colon ("Fivetran : Role" too). */
export function splitTitle(raw: string): { company: string | null; title: string } {
  const i = raw.indexOf(":")
  if (i <= 0) return { company: null, title: raw.trim() }
  const company = raw.slice(0, i).trim()
  const title = raw.slice(i + 1).trim()
  return title ? { company: company || null, title } : { company: null, title: raw.trim() }
}

/** Parse one RSS item; null when it lacks a usable link or title. */
export function parseItem(item: string): FeedItem | null {
  const link = rssField(item, "link") ?? rssField(item, "guid")
  const id = link ? normalizeId(link) : null
  const rawTitle = cleanText(rssField(item, "title"))
  if (!id || !rawTitle) return null
  const { company, title } = splitTitle(rawTitle)
  const timestamp = rfc822ToTimestamp(rssField(item, "pubDate"))
  const description = rssField(item, "description")
  return {
    id,
    title,
    company,
    location: cleanText(rssField(item, "region")),
    date: timestamp !== null ? new Date(timestamp).toISOString().slice(0, 10) : null,
    url: `${BASE_URL}/remote-jobs/${id}`,
    category: cleanText(rssField(item, "category")),
    type: cleanText(rssField(item, "type")),
    skills: cleanText(rssField(item, "skills")),
    timestamp,
    descriptionText: description ? htmlToText(description) : "",
  }
}

/** Split a feed into <item> chunks and parse each independently. */
export function parseFeed(xml: string): FeedItem[] {
  const items: FeedItem[] = []
  for (const m of xml.matchAll(/<item(?:\s[^>]*)?>([\s\S]*?)<\/item>/gi)) {
    try {
      const parsed = parseItem(m[1])
      if (parsed) items.push(parsed)
    } catch {
      // One malformed item must not sink the feed.
    }
  }
  return items
}

/** Merge feeds: dedupe on id (a job can sit in several category feeds), newest first. */
export function mergeItems(feeds: FeedItem[][]): FeedItem[] {
  const seen = new Map<string, FeedItem>()
  for (const feed of feeds) for (const item of feed) if (!seen.has(item.id)) seen.set(item.id, item)
  return [...seen.values()].sort((a, b) => (b.timestamp ?? 0) - (a.timestamp ?? 0))
}

// ---------------------------------------------------------------------------
// Client-side query

/** Lowercase, hyphens/underscores/slashes to spaces, whitespace collapsed. */
function normalize(text: string): string {
  return text.toLowerCase().replace(/[-_/]+/g, " ").replace(/\s+/g, " ").trim()
}

function escapeRegExp(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")
}

/** One alternative: every term must match (phrases contiguously). */
type Alternative = RegExp[]

/**
 * Compile --query into alternatives. Syntax (CLI-defined, the feeds take no
 * query): bare words must ALL appear, in any order, as whole words; "double
 * quotes" make an exact phrase, word order included; uppercase OR separates
 * alternatives (match any). Single quotes are ordinary characters and are
 * dropped. Matching is case-insensitive, on word boundaries ("ai" does not
 * match "email"), and treats hyphens as spaces ("full stack" = "Full-Stack").
 */
export function compileQuery(query: string): Alternative[] {
  const alts: Alternative[] = []
  for (const part of query.split(/\s+OR\s+/)) {
    const terms: string[] = []
    const re = /"([^"]*)"|(\S+)/g
    let m: RegExpExecArray | null
    while ((m = re.exec(part)) !== null) {
      const raw = m[1] ?? m[2].replace(/['"]/g, "")
      const term = normalize(raw)
      if (term) terms.push(term)
    }
    if (terms.length) {
      alts.push(
        terms.map((t) => new RegExp(`(?<![a-z0-9])${t.split(" ").map(escapeRegExp).join(" ")}(?![a-z0-9])`)),
      )
    }
  }
  return alts
}

/**
 * The text --query searches: title, company, skills and the visible description.
 * Not the category: every item in the full-stack feed is labelled "Full-Stack
 * Programming", so including it made "full stack" match a whole feed.
 */
export function haystack(item: FeedItem): string {
  return normalize([item.title, item.company, item.skills, item.descriptionText].filter(Boolean).join(" \n "))
}

export function matchesQuery(item: FeedItem, alts: Alternative[]): boolean {
  if (alts.length === 0) return true
  const text = haystack(item)
  return alts.some((terms) => terms.every((re) => re.test(text)))
}

/** --region: keep items whose region contains any of the comma-separated values (case-insensitive). */
export function matchesRegion(item: FeedItem, regions: string[]): boolean {
  if (regions.length === 0) return true
  const loc = (item.location ?? "").toLowerCase()
  return regions.some((r) => loc.includes(r.toLowerCase()))
}

// ---------------------------------------------------------------------------
// Job page (detail)

export interface JobDetail {
  id: string
  title: string
  company: string | null
  location: string | null
  date: string | null
  url: string
  category: string | null
  employmentType: string | null
  validThrough: string | null
  description: string | null
}

/** A single string value from the page's JSON-LD block, read by regex (the block is not valid JSON). */
function ldValue(html: string, key: string): string | null {
  const m = html.match(new RegExp(`"${key}"\\s*:\\s*"([^"]*)"`))
  return m ? cleanText(m[1]) : null
}

/** Parse a /remote-jobs/<slug> page. Returns null when neither a title nor a description is found. */
export function parseJobPage(html: string, id: string): JobDetail | null {
  const titleHtml = html.match(/class="lis-container__header__hero__company-info__title"[^>]*>([\s\S]*?)<\/h1>/i)?.[1]
  const title = cleanText(titleHtml) ?? ldValue(html, "title")

  const org = html.match(/"hiringOrganization"\s*:\s*\{[^}]*?"name"\s*:\s*"([^"]*)"/)
  const sidebarCompany = html.match(/class="lis-container__job__sidebar__companyDetails__info__title"[^>]*>\s*<h3[^>]*>([\s\S]*?)<\/h3>/i)?.[1]
  const company = cleanText(org?.[1]) ?? cleanText(sidebarCompany)

  const regions = [...html.matchAll(/class="[^"]*\bbox--region\b[^"]*"[^>]*>([\s\S]*?)<\/span>/gi)]
    .map((m) => cleanText(m[1]))
    .filter((r): r is string => !!r)
  const location = regions.length ? [...new Set(regions)].join(", ") : null

  const descHtml = extractDivContent(html, "lis-container__job__content__description")
  const description = descHtml ? htmlToText(descHtml) || null : null

  if (!title && !description) return null
  const posted = ldValue(html, "datePosted")
  const valid = ldValue(html, "validThrough")
  return {
    id,
    title: title ?? "(untitled)",
    company,
    location,
    date: posted && /^\d{4}-\d{2}-\d{2}/.test(posted) ? posted.slice(0, 10) : null,
    url: `${BASE_URL}/remote-jobs/${id}`,
    category: ldValue(html, "occupationalCategory"),
    employmentType: ldValue(html, "employmentType"),
    validThrough: valid && /^\d{4}-\d{2}-\d{2}/.test(valid) ? valid.slice(0, 10) : null,
    description,
  }
}
