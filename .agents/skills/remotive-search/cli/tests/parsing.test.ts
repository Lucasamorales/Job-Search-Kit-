import { describe, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import {
  fixMojibake,
  htmlToText,
  parseFeed,
  parseJobPage,
  parseQuery,
  parseRegion,
  toJob,
  toJobDetail,
} from "../src/helpers";
import { filterJobs, type SearchOpts } from "../src/commands/search";
import { normalizeId } from "../src/commands/detail";

// Fixtures are trimmed captures of the live API feed and one job page
// (2026-11-10); see fixtures/README.md.
const FEED = readFileSync(join(import.meta.dir, "fixtures/feed.json"), "utf8");
const PAGE = readFileSync(join(import.meta.dir, "fixtures/job-page.html"), "utf8");
const raws = parseFeed(FEED);

const base: SearchOpts = { page: 1, limit: 20, format: "json" };
const ids = (opts: Partial<SearchOpts>, now?: number) =>
  filterJobs(raws, { ...base, ...opts }, now).results.map((j) => j.id);

describe("parseFeed / toJob", () => {
  test("maps the feed fields onto the portal contract", () => {
    expect(raws).toHaveLength(4);
    const job = toJob(raws.find((r) => r.id === 2091165)!)!;
    expect(job).toMatchObject({
      id: "2091165",
      title: "Full-Stack Developer",
      company: "Fluence International, Inc.",
      location: "Worldwide",
      date: "2026-10-29",
      url: "https://remotive.com/remote-jobs/software-development/full-stack-developer-2091165",
      category: "Software Development",
      job_type: "contract",
      salary: "$3.5k–$5k/month",
      source: "Remotive",
    });
    expect(job.tags).toContain("api");
    expect(job.tags).toContain("AWS");
    expect(Object.keys(job).some((k) => /logo/.test(k))).toBe(false);
    for (const r of raws) {
      const j = toJob(r)!;
      for (const key of ["id", "title", "company", "location", "date", "url"]) expect(key in j).toBe(true);
    }
  });

  test("a non-JSON body or a body without jobs is an error, not an empty result", () => {
    expect(() => parseFeed("<html>blocked</html>")).toThrow(/not JSON/);
    expect(() => parseFeed('{"0-legal-notice":"x"}')).toThrow(/no jobs array/);
  });

  test("a record without an id or title is skipped; an off-host url is replaced", () => {
    expect(toJob({ title: "x" })).toBeNull();
    expect(toJob({ id: 5, title: "  " })).toBeNull();
    expect(toJob({ id: 1234, title: "Dev", url: "https://evil.example/x" })!.url).toBe(
      "https://remotive.com/remote-jobs/software-development/job-1234",
    );
    expect(toJob({ id: 1234, title: "Dev", candidate_required_location: "" })!.location).toBeNull();
  });

  test("toJobDetail renders the HTML description as readable text", () => {
    const d = toJobDetail(raws.find((r) => r.id === 2091165)!)!;
    expect(d.via).toBe("feed");
    expect(d.description).toContain("Full-Stack Developer");
    expect(d.description).not.toMatch(/<[a-z]/i);
  });
});

describe("client-side filters", () => {
  test("--query matches whole words across title, tags and description", () => {
    const hits = ids({ query: "full stack" });
    expect(hits).toContain("2091165");
    expect(hits).toContain("2069746");
    expect(hits).not.toContain("2091168");
  });

  test("double quotes make an ordered phrase; bare words match in any order", () => {
    expect(ids({ query: "stack full" })).toContain("2091165");
    expect(ids({ query: '"stack full"' })).not.toContain("2091165");
    expect(ids({ query: '"full stack"' })).toContain("2091165");
  });

  test("words match whole, case- and accent-insensitively", () => {
    expect(parseQuery('Desarrolládor "Full-Stack" C++')).toEqual(["desarrollador", "full stack", "c++"]);
    expect(ids({ query: "FULL-STACK" })).toContain("2091165");
    expect(ids({ query: "stac" })).toEqual([]);
  });

  test("--region latam keeps worldwide/LATAM postings and drops US-only ones", () => {
    const hits = ids({ region: parseRegion("latam") });
    expect(hits).toContain("2091165"); // Worldwide
    expect(hits).not.toContain("2091168"); // USA
    expect(hits).not.toContain("2069746"); // USA, Canada, USA timezones
    expect(ids({ region: parseRegion("mexico") })).toEqual(["2091135"]);
  });

  test("--region none keeps postings without a location", () => {
    const noLoc = [{ id: 1, title: "Dev", candidate_required_location: "" }, ...raws];
    const hits = filterJobs(noLoc, { ...base, region: parseRegion("none") }).results.map((j) => j.id);
    expect(hits).toEqual(["1"]);
  });

  test("--category matches the category name from its slug", () => {
    const hits = ids({ category: "software-dev" });
    expect(hits).toContain("2091165");
    expect(hits).not.toContain("2091168");
  });

  test("--jobage keeps postings newer than N days", () => {
    const now = Date.parse("2026-11-10T00:00:00Z");
    expect(ids({ jobage: 7 }, now)).toEqual(["2091168"]);
    expect(ids({ jobage: 365 }, now)).toHaveLength(4);
  });

  test("--page and --limit paginate the filtered list and report the total", () => {
    const p1 = filterJobs(raws, { ...base, limit: 3 });
    const p2 = filterJobs(raws, { ...base, limit: 3, page: 2 });
    expect(p1.total).toBe(4);
    expect(p1.results).toHaveLength(3);
    expect(p2.results).toHaveLength(1);
    expect(p2.results[0].id).not.toBe(p1.results[0].id);
  });
});

describe("job page fallback", () => {
  test("parses the schema.org JobPosting and removes Remotive's title decoration", () => {
    const d = parseJobPage(PAGE, "2086540")!;
    expect(d.title).toBe("Inside Sales Contractor");
    expect(d.company).toBe("Credit Wellness, LLC");
    expect(d.url).toBe("https://remotive.com/remote-jobs/sales/inside-sales-contractor-2086540");
    expect(d.date).toBe("2026-11-08");
    expect(d.via).toBe("page");
    expect(d.description).toContain("\n");
    expect(d.description).not.toMatch(/<[a-z]/i);
  });

  test("a page without JSON-LD yields null", () => {
    expect(parseJobPage("<html><body>nothing</body></html>", "1")).toBeNull();
  });
});

describe("text helpers", () => {
  test("htmlToText keeps paragraph and list breaks and decodes entities", () => {
    const text = htmlToText("<p>About&nbsp;us</p><ul><li>Python &amp; Go</li><li>React</li></ul><p>Apply</p>");
    expect(text).toBe("About us\n\n- Python & Go\n- React\n\nApply");
  });

  test("fixMojibake repairs double-encoded UTF-8 and leaves correct text alone", () => {
    expect(fixMojibake("ADVPL JÃºnior")).toBe("ADVPL Júnior");
    expect(fixMojibake("DiseÃ±ador")).toBe("Diseñador");
    expect(fixMojibake("Diseñador café ©")).toBe("Diseñador café ©");
  });
});

describe("normalizeId", () => {
  test("accepts ids, remotive.com URLs (any case) and slugs", () => {
    expect(normalizeId("2091165")).toEqual({ id: "2091165", url: null });
    expect(normalizeId("https://remotive.com/remote-jobs/software-development/full-stack-developer-2091165")).toEqual({
      id: "2091165",
      url: "https://remotive.com/remote-jobs/software-development/full-stack-developer-2091165",
    });
    expect(normalizeId("REMOTIVE.COM/remote-jobs/sales/inside-sales-contractor-2086540")?.id).toBe("2086540");
    expect(normalizeId("full-stack-developer-2091165")?.id).toBe("2091165");
  });

  test("rejects other hosts, look-alikes and userinfo tricks", () => {
    expect(normalizeId("https://boards.greenhouse.io/acme/jobs/2091165")).toBeNull();
    expect(normalizeId("https://remotive.com.evil.io/remote-jobs/x/y-2091165")).toBeNull();
    expect(normalizeId("https://remotive.com@evil.io/remote-jobs/x/y-2091165")).toBeNull();
    expect(normalizeId("not an id")).toBeNull();
  });
});
