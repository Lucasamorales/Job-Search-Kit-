import { BASE, htmlFetch, normalizeId, parseDetail, stripInvisible, writeError } from "../helpers.js"

export interface DetailOpts {
  id: string
  format: "json" | "plain"
}

export async function runDetail(opts: DetailOpts, today: Date = new Date()): Promise<number> {
  const target = normalizeId(opts.id)
  if (!target) {
    writeError(
      `Could not parse a Startups Argentina posting id from "${opts.id}" - pass the id (UUID) from a search result or a startupsargentina.com/empleos/... URL`,
      "BAD_ID",
    )
    return 1
  }
  try {
    const html = await htmlFetch(`${BASE}${target.path}`)
    if (!html) {
      writeError("Job not found", "NOT_FOUND")
      return 1
    }
    const job = stripInvisible(parseDetail(html, target.id, today))
    if (job.title === "(untitled)" && !job.description) {
      writeError("Job not found (the page carried no posting)", "NOT_FOUND")
      return 1
    }

    if (opts.format === "plain") {
      const factLines = Object.entries(job.facts)
        .filter(([k]) => k !== "Ubicación")
        .map(([k, v]) => `${k}: ${v}`)
      const lines = [
        job.title,
        `${job.company || "—"} · ${job.location || "—"}`,
        "",
        job.department ? `Área: ${job.department}` : "",
        job.date ? `Published: ${job.date}` : "",
        ...factLines,
        "",
        job.description || "(no description)",
        "",
        `URL: ${job.url}`,
        job.applyUrl ? `Apply (employer site): ${job.applyUrl}` : "",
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
