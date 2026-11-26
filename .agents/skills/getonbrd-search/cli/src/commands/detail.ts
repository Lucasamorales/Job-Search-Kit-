import {
  BASE,
  EXPAND,
  companyIdFromPage,
  detailFromApi,
  htmlFetch,
  jsonFetch,
  normalizeId,
  parseJobPage,
  stripInvisible,
  writeError,
  type ApiList,
  type JobDetail,
} from "../helpers.js"

export interface DetailOpts {
  id: string
  format: "json" | "plain"
}

/** Company job lists are short; stop after this many 100-job pages. */
const MAX_COMPANY_PAGES = 3

async function findInCompanyList(companyId: string, slug: string): Promise<JobDetail | null> {
  for (let page = 1; page <= MAX_COMPANY_PAGES; page++) {
    const params = new URLSearchParams({ per_page: "100", page: String(page), expand: EXPAND })
    const list = await jsonFetch<ApiList>(
      `${BASE}/api/v0/companies/${encodeURIComponent(companyId)}/jobs?${params.toString()}`,
    )
    if (!list || !Array.isArray(list.data)) return null
    const hit = list.data.find((j) => j.id === slug)
    if (hit) return detailFromApi(hit)
    const total = list.meta?.total_pages
    if (typeof total !== "number" || page >= total) return null
  }
  return null
}

export async function runDetail(opts: DetailOpts): Promise<number> {
  const slug = normalizeId(opts.id)
  if (!slug) {
    writeError(
      `Could not parse a Get on Board job id from "${opts.id}" - pass the id from a search result or a getonbrd.com/jobs/... URL`,
      "BAD_ID",
    )
    return 1
  }
  try {
    // The public page is the only unauthenticated way to learn which company
    // posted a job; /api/v0/jobs/{id} requires a company API key.
    const html = await htmlFetch(`${BASE}/jobs/${encodeURIComponent(slug)}`)
    if (!html) {
      writeError("Job not found", "NOT_FOUND")
      return 1
    }
    const companyId = companyIdFromPage(html)
    let job = companyId ? await findInCompanyList(companyId, slug) : null
    if (!job) job = parseJobPage(html, slug)
    if (job.title === "(untitled)" && !job.description) {
      writeError("Job not found (the page carried no posting)", "NOT_FOUND")
      return 1
    }
    job = stripInvisible(job)

    if (opts.format === "plain") {
      const salary =
        job.salaryMin !== null || job.salaryMax !== null
          ? `Gross salary (USD/month, reference):${job.salaryMin ?? "?"}–${job.salaryMax ?? "?"}`
          : ""
      const lines = [
        job.title,
        `${job.company || "—"} · ${job.location || "—"}`,
        "",
        job.date ? `Published: ${job.date}` : "",
        job.seniority ? `Seniority: ${job.seniority}` : "",
        job.modality ? `Employment: ${job.modality}` : "",
        job.remoteModality ? `Remote modality: ${job.remoteModality}` : "",
        job.category ? `Category: ${job.category}` : "",
        salary,
        "",
        job.description || "(no description)",
        "",
        `URL: ${job.url}`,
      ].filter((l) => l !== "")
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
