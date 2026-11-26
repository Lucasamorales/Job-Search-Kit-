// Data source: Startups Argentina's public, server-rendered HTML pages.
//   - Keyword search:  /jobs?q=<keywords>  (up to 60 cards, portal-reported total)
//   - Browse listing:  /empleos?area=&modo=&page=  (24 rows per page)
//   - Posting detail:  /empleos/<company>/<uuid>/<slug>  (JSON-LD + rendered description)
// robots.txt disallows /api/ for every user agent, so this CLI never calls the
// site's JSON endpoints (/api/jobs/keyword-search, /api/mcp, ...) even though
// the browser UI does; it reads only the HTML pages a visitor would load.

export const BASE = "https://www.startupsargentina.com"
/** Keyword search renders at most this many cards (verified live: 194 matches -> 60 cards). */
export const KEYWORD_CAP = 60

const UA = "Mozilla/5.0 (compatible; startupsargentina-cli/1.0)"

export function writeError(error: string, code: string): void {
  process.stderr.write(JSON.stringify({ error, code }) + "\n")
}

/** Fetch HTML with exponential backoff + jitter on 429/5xx (max 6 retries). Returns "" on a 404. */
export async function htmlFetch(url: string): Promise<string> {
  const maxRetries = 6
  let delay = 500
  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    const response = await fetch(url, {
      headers: {
        "User-Agent": UA,
        Accept: "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-AR,es;q=0.9,en;q=0.8",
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
    if (response.status === 404) return ""
    if (!response.ok) {
      throw new Error(`Request failed: ${response.status} ${response.statusText}`)
    }
    return response.text()
  }
  throw new Error("Request failed after max retries")
}

export interface JobCard {
  id: string
  title: string
  company: string | null
  location: string | null
  /** YYYY-MM-DD. Exact on keyword results; derived from "hace N semanas"-style text on the listing. */
  date: string | null
  url: string
  /** The date text the portal showed ("6 nov", "hace 3 semanas"). */
  dateText: string | null
  /** True when `date` was derived from a coarse relative age (weeks/months/years). */
  dateApproximate: boolean
  department: string | null
  /** Remoto / Híbrido / Presencial (listing), or the raw tag the card showed (keyword results). */
  workMode: string | null
  companySlug: string | null
}

export interface JobDetail {
  id: string
  title: string
  company: string | null
  location: string | null
  date: string | null
  url: string
  department: string | null
  /** The employer's own apply link, with the portal's utm_* tracking removed. Never fetched by this CLI. */
  applyUrl: string | null
  /** Label -> value pairs from the posting's fact list (Ubicación, Publicada, ...). */
  facts: Record<string, string>
  description: string | null
}

// ---------------------------------------------------------------------------
// Dates
// ---------------------------------------------------------------------------

const MONTHS: Record<string, number> = {
  ene: 1, enero: 1, feb: 2, febrero: 2, mar: 3, marzo: 3, abr: 4, abril: 4, may: 5, mayo: 5,
  jun: 6, junio: 6, jul: 7, julio: 7, ago: 8, agosto: 8, sep: 9, sept: 9, set: 9, septiembre: 9,
  setiembre: 9, oct: 10, octubre: 10, nov: 11, noviembre: 11, dic: 12, diciembre: 12,
}

function iso(d: Date): string {
  return d.toISOString().slice(0, 10)
}

function utcDay(y: number, m: number, d: number): Date | null {
  const dt = new Date(Date.UTC(y, m - 1, d))
  return dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d ? dt : null
}

/**
 * "6 nov" (keyword cards carry no year) -> the most recent such date not after
 * `today` (+1 day of clock slack). "6 de noviembre de 2026" (detail facts) is
 * taken as written.
 */
export function parseSpanishDate(text: string, today: Date): string | null {
  const t = text.trim().toLowerCase().replace(/\./g, "")
  const m = t.match(/^(\d{1,2})\s+(?:de\s+)?([a-záéíóú]+)(?:\s+(?:de\s+)?(\d{4}))?$/)
  if (!m) return null
  const day = Number(m[1])
  const month = MONTHS[m[2]]
  if (!month) return null
  if (m[3]) {
    const dt = utcDay(Number(m[3]), month, day)
    return dt ? iso(dt) : null
  }
  const limit = today.getTime() + 86400_000
  let dt = utcDay(today.getUTCFullYear(), month, day)
  if (dt && dt.getTime() > limit) dt = utcDay(today.getUTCFullYear() - 1, month, day)
  return dt ? iso(dt) : null
}

/**
 * The listing's relative ages: "hoy", "ayer", "hace 4 días", "hace 3 semanas",
 * "hace 2 meses", "hace un año". Weeks/months/years are coarse, so the date is
 * the newest it could be and flagged approximate.
 */
export function parseRelativeDate(text: string, today: Date): { date: string; approximate: boolean } | null {
  const t = text.trim().toLowerCase()
  const day = 86400_000
  if (t === "hoy" || /^hace\s+(?:\d+|un|una|unos|unas)\s+(?:segundos?|minutos?|horas?)$/.test(t)) {
    return { date: iso(today), approximate: false }
  }
  if (t === "ayer") return { date: iso(new Date(today.getTime() - day)), approximate: false }
  const m = t.match(/^hace\s+(\d+|un|una)\s+(días?|dias?|semanas?|mes(?:es)?|años?|anos?)$/)
  if (!m) return null
  const n = /^\d+$/.test(m[1]) ? Number(m[1]) : 1
  const unit = m[2]
  if (unit.startsWith("d")) return { date: iso(new Date(today.getTime() - n * day)), approximate: false }
  const days = unit.startsWith("sem") ? 7 * n : unit.startsWith("mes") ? 30 * n : 365 * n
  return { date: iso(new Date(today.getTime() - days * day)), approximate: true }
}

// ---------------------------------------------------------------------------
// Search pages
// ---------------------------------------------------------------------------

const JOB_HREF = /href="\/empleos\/([a-z0-9-]+)\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\/([a-z0-9-]*)[^"]*"/i

function jobUrl(company: string, id: string, slug: string): string {
  return `${BASE}/empleos/${company}/${id}${slug ? `/${slug}` : ""}`
}

/** Total the keyword page reports ("45 vacantes encontradas para ..."). */
export function keywordTotal(html: string): number | null {
  const m = html.match(/>\s*(\d+)\s*(?:<!--\s*-->\s*)*vacantes?\s+encontradas?/i)
  return m ? Number(m[1]) : null
}

/**
 * Keyword search results (/jobs?q=). Each card is an
 * <article class="job-card"> and is parsed on its own, so one malformed card
 * cannot break the rest.
 */
export function parseKeywordResults(html: string, today: Date): { total: number | null; cards: JobCard[] } {
  const cards: JobCard[] = []
  const chunks = visibleHtml(html).split(/<article\b[^>]*class="[^"]*\bjob-card\b[^"]*"[^>]*>/i).slice(1)
  for (const raw of chunks) {
    const chunk = raw.split(/<\/article>/i)[0]
    const role = chunk.match(/class="job-card__role"[^>]*>([\s\S]*?)(?=<div\b[^>]*class="job-card__meta"|$)/i)?.[1] ?? chunk
    const link = role.match(new RegExp(`<a\\b[^>]*${JOB_HREF.source}[^>]*>([\\s\\S]*?)</a>`, "i"))
    if (!link) continue
    const [, companySlug, id, slug, titleHtml] = link
    const title = clean(titleHtml)
    if (!title) continue
    const companyBlock = chunk.match(/class="job-card__company"[^>]*>([\s\S]*?)(?=<div\b[^>]*class="job-card__role")/i)?.[1] ?? ""
    const companyName = companyBlock.match(/<a\b[^>]*href="\/startups\/[^"]*"[^>]*>([\s\S]*?)<\/a>/i)?.[1]
    const dateText = role.match(/^\s*<span\b[^>]*>([\s\S]*?)<\/span>/i)?.[1]
    const department = role.match(/<\/h2>\s*<p\b[^>]*>([\s\S]*?)<\/p>/i)?.[1]
    const meta = chunk.match(/class="job-card__meta"[^>]*>([\s\S]*?)<\/div>/i)?.[1] ?? ""
    const metaSpans = [...meta.matchAll(/<span\b[^>]*>([\s\S]*?)<\/span>/gi)].map((m) => clean(m[1])).filter(Boolean)
    const dText = dateText ? clean(dateText) : null
    cards.push({
      id: id.toLowerCase(),
      title,
      company: companyName ? clean(companyName) || null : null,
      location: metaSpans[0] ?? null,
      date: dText ? parseSpanishDate(dText, today) : null,
      url: jobUrl(companySlug.toLowerCase(), id.toLowerCase(), slug.toLowerCase()),
      dateText: dText,
      dateApproximate: false,
      department: department ? clean(department) || null : null,
      workMode: metaSpans.length > 1 ? metaSpans.slice(1).join(" · ") : null,
      companySlug: companySlug.toLowerCase(),
    })
  }
  return { total: keywordTotal(html), cards }
}

const WORK_MODES = /^(remoto|híbrido|hibrido|presencial)$/i
const DATE_TEXT = /^(hoy|ayer|hace\s.+|\d{1,2}\s+[a-záéíóú]+\.?(?:\s+\d{4})?)$/i

/**
 * Browse listing (/empleos). Each row is one <a href="/empleos/<company>/<uuid>/<slug>">
 * holding <strong>title</strong> and "<b>Company</b> · location · mode · age".
 */
export function parseListing(html: string, today: Date): { page: number | null; totalPages: number | null; cards: JobCard[] } {
  const cards: JobCard[] = []
  const src = visibleHtml(html)
  const rowRe = new RegExp(`<a\\b[^>]*${JOB_HREF.source}[^>]*>([\\s\\S]*?)</a>`, "gi")
  for (const m of src.matchAll(rowRe)) {
    const [, companySlug, id, slug, inner] = m
    const title = inner.match(/<strong\b[^>]*>([\s\S]*?)<\/strong>/i)?.[1]
    if (!title || !clean(title)) continue
    const line = inner.match(/<span\b[^>]*>\s*<b\b[^>]*>([\s\S]*?)<\/b>([\s\S]*?)<\/span>/i)
    const company = line ? clean(line[1]) || null : null
    const rest = line ? clean(line[2]).split("·").map((p) => p.trim()).filter(Boolean) : []
    let dateText: string | null = null
    let workMode: string | null = null
    if (rest.length && DATE_TEXT.test(rest[rest.length - 1])) dateText = rest.pop() ?? null
    const modeIdx = rest.findIndex((p) => WORK_MODES.test(p))
    if (modeIdx !== -1) workMode = rest.splice(modeIdx, 1)[0]
    let date: string | null = null
    let approximate = false
    if (dateText) {
      const rel = parseRelativeDate(dateText, today)
      if (rel) {
        date = rel.date
        approximate = rel.approximate
      } else {
        date = parseSpanishDate(dateText, today)
      }
    }
    cards.push({
      id: id.toLowerCase(),
      title: clean(title),
      company,
      location: rest.join(" · ") || null,
      date,
      url: jobUrl(companySlug.toLowerCase(), id.toLowerCase(), slug.toLowerCase()),
      dateText,
      dateApproximate: approximate,
      department: null,
      workMode,
      companySlug: companySlug.toLowerCase(),
    })
  }
  const pager = clean(src.match(/P[áa]gina\s*(?:<!--\s*-->\s*)*\d+\s*(?:<!--\s*-->\s*)*de\s*(?:<!--\s*-->\s*)*\d+/i)?.[0] ?? "")
  const pm = pager.match(/(\d+)\s+de\s+(\d+)/)
  return { page: pm ? Number(pm[1]) : null, totalPages: pm ? Number(pm[2]) : null, cards }
}

// ---------------------------------------------------------------------------
// Detail
// ---------------------------------------------------------------------------

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
export const STARTUPSARGENTINA_HOST = /(^|\.)startupsargentina\.com$/i

/**
 * Accept the posting UUID (the `id` search returns) or a posting URL on
 * startupsargentina.com (/empleos/<company>/<uuid>/<slug>). Returns the path
 * to fetch, rebuilt from validated segments - never the raw input - or null.
 * A URL on any other host (e.g. the employer's apply link) is rejected.
 */
export function normalizeId(input: string): { id: string; path: string } | null {
  const trimmed = input.trim()
  // /empleos/<any>/<uuid>/<any> 308-redirects to the canonical posting URL.
  if (UUID.test(trimmed)) return { id: trimmed.toLowerCase(), path: `/empleos/x/${trimmed.toLowerCase()}/x` }
  const hasScheme = /^https?:\/\//i.test(trimmed)
  if (!hasScheme && !/^[a-z0-9.-]+\.[a-z]{2,}(\/|$)/i.test(trimmed)) return null
  let parsed: URL
  try {
    parsed = new URL(hasScheme ? trimmed : `https://${trimmed}`)
  } catch {
    return null
  }
  if (!STARTUPSARGENTINA_HOST.test(parsed.hostname)) return null
  const segs = parsed.pathname.split("/").filter(Boolean)
  if (segs[0] !== "empleos" || segs.length < 3 || segs.length > 4 || !UUID.test(segs[2])) return null
  const company = /^[a-z0-9-]+$/i.test(segs[1]) ? segs[1].toLowerCase() : "x"
  const slug = segs[3] && /^[a-z0-9-]+$/i.test(segs[3]) ? segs[3].toLowerCase() : "x"
  const id = segs[2].toLowerCase()
  return { id, path: `/empleos/${company}/${id}/${slug}` }
}

interface LdJobPosting {
  "@type"?: unknown
  title?: unknown
  description?: unknown
  datePosted?: unknown
  url?: unknown
  hiringOrganization?: { name?: unknown }
  jobLocation?: { address?: { addressLocality?: unknown; addressCountry?: unknown } }
}

function findJobPosting(html: string): LdJobPosting | null {
  for (const m of html.matchAll(/<script\b[^>]*type="application\/ld\+json"[^>]*>([\s\S]*?)<\/script\s*>/gi)) {
    let data: unknown
    try {
      data = JSON.parse(m[1])
    } catch {
      continue
    }
    const nodes: unknown[] = Array.isArray(data)
      ? data
      : data && typeof data === "object" && Array.isArray((data as { "@graph"?: unknown[] })["@graph"])
        ? (data as { "@graph": unknown[] })["@graph"]
        : [data]
    for (const n of nodes) {
      if (n && typeof n === "object" && (n as LdJobPosting)["@type"] === "JobPosting") return n as LdJobPosting
    }
  }
  return null
}

function s(v: unknown): string | null {
  return typeof v === "string" && v.trim() ? v.trim() : null
}

/** Drop the portal's utm_* referral parameters from the employer's apply link. */
export function stripTracking(href: string): string {
  try {
    const u = new URL(href)
    for (const k of [...u.searchParams.keys()]) if (/^utm_/i.test(k)) u.searchParams.delete(k)
    return u.toString()
  } catch {
    return href
  }
}

export function parseDetail(html: string, id: string, today: Date): JobDetail {
  const ld = findJobPosting(html)
  const page = visibleHtml(html)
  const hero = extractTag(page, "header", /class="[^"]*\bjob-detail-hero\b/) ?? page
  const h1 = hero.match(/<h1\b[^>]*>([\s\S]*?)<\/h1>/i)?.[1]
  const companyA = hero.match(/<a\b[^>]*class="[^"]*\bjob-detail-company\b[^"]*"[^>]*>([\s\S]*?)<\/a>/i)
  const department = companyA
    ? hero.slice((companyA.index ?? 0) + companyA[0].length).match(/^\s*<span\b[^>]*>([\s\S]*?)<\/span>/i)?.[1]
    : undefined

  const facts: Record<string, string> = {}
  const dl = hero.match(/<dl\b[^>]*class="[^"]*\bjob-detail-facts\b[^"]*"[^>]*>([\s\S]*?)<\/dl>/i)?.[1] ?? ""
  for (const f of dl.matchAll(/<dt\b[^>]*>([\s\S]*?)<\/dt>\s*<dd\b[^>]*>([\s\S]*?)<\/dd>/gi)) {
    const k = clean(f[1])
    const v = clean(f[2])
    if (k && v) facts[k] = v
  }

  const applyTag = page.match(/<a\b[^>]*class="[^"]*\bjob-detail-apply__button\b[^"]*"[^>]*>/i)?.[0]
  const applyHref = applyTag?.match(/\bhref="([^"]+)"/i)?.[1]

  const ldDate = s(ld?.datePosted)?.match(/^\d{4}-\d{2}-\d{2}/)?.[0] ?? null
  const factDate = facts["Publicada"] ? parseSpanishDate(facts["Publicada"], today) : null
  const ldLoc = [s(ld?.jobLocation?.address?.addressLocality)].filter(Boolean).join(", ")

  const descHtml = extractTag(page, "div", /class="[^"]*\bjob-description\b/)
  let description = descHtml ? htmlToText(descHtml) : ""
  if (!description && s(ld?.description)) {
    // JSON-LD carries the same text as Markdown; it may still hold markup.
    description = String(ld!.description).split("\n").map((l) => clean(l)).join("\n").replace(/\n{3,}/g, "\n\n").trim()
  }

  const ldUrl = s(ld?.url)
  return {
    id,
    title: h1 ? clean(h1) : s(ld?.title) ? clean(String(ld!.title)) : "(untitled)",
    company: companyA ? clean(companyA[1]) || null : s(ld?.hiringOrganization?.name) ? clean(String(ld!.hiringOrganization!.name)) : null,
    location: facts["Ubicación"] ?? (ldLoc || null),
    date: ldDate ?? factDate,
    url: ldUrl && ldUrl.startsWith(`${BASE}/empleos/`) ? ldUrl : `${BASE}/empleos/x/${id}/x`,
    department: department ? clean(department) || null : null,
    applyUrl: applyHref ? stripTracking(decodeHtmlEntities(applyHref)) : null,
    facts,
    description: description || null,
  }
}

// ---------------------------------------------------------------------------
// HTML -> text (shared conventions with linkedin-search/cli/src/helpers.ts)
// ---------------------------------------------------------------------------

/** Inner HTML of the first <tag> whose opening tag matches `attr`, counting nested same-name tags. */
export function extractTag(html: string, tag: string, attr: RegExp): string | null {
  const open = new RegExp(`<${tag}\\b[^>]*${attr.source}[^>]*>`, "i").exec(html)
  if (!open) return null
  const same = new RegExp(`<(/?)${tag}\\b[^>]*>`, "gi")
  same.lastIndex = open.index + open[0].length
  let depth = 1
  let m: RegExpExecArray | null
  while ((m = same.exec(html)) !== null) {
    if (m[1]) depth--
    else if (!m[0].endsWith("/>")) depth++
    if (depth === 0) return html.slice(open.index + open[0].length, m.index)
  }
  return null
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
