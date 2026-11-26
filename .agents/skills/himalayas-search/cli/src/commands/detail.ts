import {
  ApiError,
  JOB_API_PREFIX,
  jsonFetch,
  normalizeId,
  parseJobDetail,
  stripInvisible,
  writeError,
} from "../helpers.js"

export interface DetailOpts {
  id: string
  format: "json" | "plain"
}

export async function runDetail(opts: DetailOpts): Promise<number> {
  const id = normalizeId(opts.id)
  if (!id) {
    writeError(
      `Could not parse a Himalayas job id from "${opts.id}" - pass the "<company>/<job-slug>" id from search or a https://himalayas.app/companies/<company>/jobs/<slug> URL`,
      "BAD_ID",
    )
    return 1
  }
  const [company, slug] = id.split("/")
  try {
    const body = await jsonFetch(`${JOB_API_PREFIX}/${encodeURIComponent(company)}/jobs/${encodeURIComponent(slug)}`)
    if (body === null) {
      writeError(`Job not found: ${id}`, "NOT_FOUND")
      return 1
    }
    const parsed = parseJobDetail(body)
    if (!parsed) {
      writeError("Unexpected Himalayas API response for this job", "DETAIL_FAILED")
      return 1
    }
    const job = stripInvisible(parsed)

    if (opts.format === "plain") {
      const header = [
        job.title,
        `${job.company || "—"} · ${job.location || "—"}`,
        job.date ? `Posted: ${job.date}` : "",
        job.employmentType ? `Employment: ${job.employmentType}` : "",
        job.seniority.length ? `Seniority: ${job.seniority.join(", ")}` : "",
        job.salary ? `Salary: ${job.salary}` : "",
        job.locationRestrictions.length ? `Open to: ${job.locationRestrictions.join(", ")}` : "Open to: no country restriction",
        job.timezoneRestrictions.length
          ? `Timezones (UTC offsets): ${job.timezoneRestrictions.join(", ")}`
          : "",
        job.expiryDate ? `Expires: ${job.expiryDate}` : "",
        "Status: ACTIVE",
      ].filter((l) => l !== "")
      const footer = [`URL: ${job.url}`, job.applyUrl ? `Apply: ${job.applyUrl}` : ""].filter((l) => l !== "")
      process.stdout.write(
        [header.join("\n"), job.description || "(no description)", footer.join("\n")].join("\n\n") + "\n",
      )
    } else {
      process.stdout.write(JSON.stringify(job, null, 2) + "\n")
    }
    return 0
  } catch (e) {
    if (e instanceof ApiError && e.status === 410) {
      const exp = (e.body as { expiryDate?: unknown } | null)?.expiryDate
      const when = typeof exp === "number" ? ` on ${new Date(exp * 1000).toISOString().slice(0, 10)}` : ""
      writeError(`Job ${id} has closed${when}`, "JOB_CLOSED")
      return 1
    }
    writeError(e instanceof Error ? e.message : String(e), "DETAIL_FAILED")
    return 1
  }
}
