import { BASE_URL, fetchPage, normalizeId, parseJobPage, stripInvisible, writeError } from "../helpers.js"

export interface DetailOpts {
  id: string
  format: "json" | "plain"
}

export async function runDetail(opts: DetailOpts): Promise<number> {
  const id = normalizeId(opts.id)
  if (!id) {
    writeError(
      `Could not parse a We Work Remotely job id from "${opts.id}" - pass the slug id from search or a https://weworkremotely.com/remote-jobs/<slug> URL`,
      "BAD_ID",
    )
    return 1
  }
  try {
    const { text: html, finalUrl } = await fetchPage(
      `${BASE_URL}/remote-jobs/${encodeURIComponent(id)}`,
      "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    )
    // A removed posting redirects to the homepage instead of answering 404.
    const landedOnJob = (() => {
      try {
        return new URL(finalUrl).pathname.startsWith("/remote-jobs/")
      } catch {
        return false
      }
    })()
    if (!html || !landedOnJob) {
      writeError(`Job not found: ${id} (removed or expired - We Work Remotely redirects those to its homepage)`, "NOT_FOUND")
      return 1
    }
    const parsed = parseJobPage(html, id)
    if (!parsed) {
      writeError(`Could not find a job posting on ${BASE_URL}/remote-jobs/${id} (expired, or the page markup changed)`, "PARSE_FAILED")
      return 1
    }
    const job = stripInvisible(parsed)

    if (opts.format === "plain") {
      const header = [
        job.title,
        `${job.company || "—"} · ${job.location || "—"}`,
        job.date ? `Posted: ${job.date}` : "",
        job.employmentType ? `Employment: ${job.employmentType}` : "",
        job.category ? `Category: ${job.category}` : "",
        job.validThrough ? `Apply before: ${job.validThrough}` : "",
      ].filter((l) => l !== "")
      process.stdout.write(
        [header.join("\n"), job.description || "(no description)", `URL: ${job.url}`].join("\n\n") + "\n",
      )
    } else {
      process.stdout.write(JSON.stringify(job, null, 2) + "\n")
    }
    return 0
  } catch (e) {
    writeError(e instanceof Error ? e.message : String(e), "DETAIL_FAILED")
    return 1
  }
}
