import { describe, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fixMojibake, htmlToText, parseFeed, parseJobPage, parseRegion, tagSlug, toJob, toJobDetail } from "../src/helpers";
import { filterJobs, type SearchOpts } from "../src/commands/search";
import { normalizeId } from "../src/commands/detail";

// Fixtures are trimmed captures of the live ?tag=python feed and one job page
// (2026-11-10); see fixtures/README.md.
const FEED = readFileSync(join(import.meta.dir, "fixtures/feed-python.json"), "utf8");
const PAGE = readFileSync(join(import.meta.dir, "fixtures/job-page.html"), "utf8");
const raws = parseFeed(FEED);

const base: SearchOpts = { page: 1, limit: 20, format: "json" };
const ids = (opts: Partial<SearchOpts>, now?: number) =>
  filterJobs(raws, { ...base, ...opts }, now).results.map((j) => j.id);

describe("parseFeed / toJob", () => {
  test("drops the leading legal-notice element", () => {
    const all = JSON.parse(FEED);
    expect(all[0].legal).toContain("API Terms of Service");
    expect(raws).toHaveLength(all.length - 1);
  });

  test("maps the feed fields onto the portal contract", () => {
    const job = toJob(raws.find((r) => r.id === "1137572")!)!;
    expect(job).toEqual({
      id: "1137572",
      title: "Senior Software Engineer LATAM",
      company: "Wagmo",
      location: null,
      date: "2026-10-26",
      url: "https://remoteok.com/remote-jobs/remote-senior-software-engineer-latam-wagmo-1137572",
      salary: "$100,000–$140,000/year",
      tags: job.tags,
      source: "Remote OK",
    });
    expect(job.tags).toContain("python");
    expect(Object.keys(job).some((k) => /logo/.test(k))).toBe(false);
  });

  test("repairs the feed's double-encoded UTF-8 and trims trailing separators", () => {
    const job = toJob(raws.find((r) => r.id === "1135333")!)!;
    expect(job.title).toBe("ADVPL Júnior");
    expect(job.location).toBe("Brasil");
  });

  test("a non-array body is an error, not an empty result", () => {
    expect(() => parseFeed("<html>blocked</html>")).toThrow(/not JSON/);
    expect(() => parseFeed('{"legal":"x"}')).toThrow(/not a JSON array/);
    expect(parseFeed('[{"legal":"x","last_updated":1}]')).toEqual([]);
  });

  test("an off-host url is replaced by the id URL", () => {
    expect(toJob({ id: "1234", position: "Dev", url: "https://evil.example/x" })!.url).toBe(
      "https://remoteok.com/remote-jobs/1234",
    );
    expect(toJob({ id: "1234", position: " " })).toBeNull();
  });

  test("toJobDetail keeps the description's paragraphs", () => {
    const d = toJobDetail(raws.find((r) => r.id === "1137572")!)!;
    expect(d.via).toBe("feed");
    expect(d.description).toContain("Remote role based in Latin America.");
    expect(d.description).toContain("\n");
    expect(d.description).not.toMatch(/<[a-z]/i);
  });
});

describe("client-side filters", () => {
  test("--query matches whole words across title, tags and description", () => {
    expect(ids({ query: "python" }).sort()).toEqual(["1135333", "1137572", "1137600", "1137690"]);
    expect(ids({ query: "latam engineer" })).toEqual(["1137572"]);
    expect(ids({ query: '"engineer senior"' })).toEqual([]);
  });

  test("--region latam keeps Anywhere and LATAM-titled postings", () => {
    const hits = ids({ region: parseRegion("latam") });
    expect(hits).toContain("1137690"); // Anywhere in the World
    expect(hits).toContain("1137572"); // no location, LATAM in the title
    expect(hits).not.toContain("1137600"); // Toronto
    expect(hits).not.toContain("1135333"); // Brasil
    expect(ids({ region: parseRegion("brasil,brazil") })).toEqual(["1135333"]);
    expect(ids({ region: parseRegion("none") })).toEqual(["1137572"]);
  });

  test("--jobage uses the posting epoch", () => {
    const now = Date.parse("2026-11-10T00:00:00Z");
    expect(ids({ jobage: 7 }, now)).toEqual(["1137690"]);
  });

  test("--page and --limit paginate and report the total", () => {
    const p2 = filterJobs(raws, { ...base, limit: 3, page: 2 });
    expect(p2.total).toBe(4);
    expect(p2.results).toHaveLength(1);
  });
});

describe("tag slugs", () => {
  test("a query maps to Remote OK's hyphenated tag", () => {
    expect(tagSlug("Full Stack")).toBe("full-stack");
    expect(tagSlug('"AI engineer"')).toBe("ai-engineer");
    expect(tagSlug("Desarrollador Júnior")).toBe("desarrollador-junior");
    expect(tagSlug(' " ')).toBeNull();
  });
});

describe("job page fallback", () => {
  test("parses the schema.org JobPosting", () => {
    const d = parseJobPage(PAGE, "1137572")!;
    expect(d).toMatchObject({
      id: "1137572",
      title: "Senior Software Engineer LATAM",
      company: "Wagmo",
      location: "Anywhere",
      date: "2026-10-26",
      url: "https://remoteok.com/remote-jobs/1137572",
      salary: "$100,000–$140,000/year",
      employment_type: "FULL_TIME",
      via: "page",
    });
    expect(d.description).toContain("Latin America");
  });
});

describe("text helpers", () => {
  test("htmlToText keeps paragraph and list breaks and decodes entities", () => {
    expect(htmlToText("<p>About&nbsp;us</p><ul><li>Python &amp; Go</li><li>React</li></ul>")).toBe(
      "About us\n\n- Python & Go\n- React",
    );
  });

  test("fixMojibake leaves correct text alone", () => {
    expect(fixMojibake("Diseñador café ©")).toBe("Diseñador café ©");
    expect(fixMojibake("DiseÃ±ador")).toBe("Diseñador");
  });
});

describe("normalizeId", () => {
  test("accepts ids, remoteok.com URLs in any case, and slugs", () => {
    expect(normalizeId("1137572")).toBe("1137572");
    expect(normalizeId("https://remoteOK.com/remote-jobs/remote-senior-software-engineer-latam-wagmo-1137572")).toBe("1137572");
    expect(normalizeId("remoteok.com/remote-jobs/1137572")).toBe("1137572");
    expect(normalizeId("remote-senior-software-engineer-latam-wagmo-1137572")).toBe("1137572");
  });

  test("rejects other hosts, look-alikes and userinfo tricks", () => {
    expect(normalizeId("https://jobs.lever.co/acme/1137572")).toBeNull();
    expect(normalizeId("https://remoteok.com.evil.io/remote-jobs/1137572")).toBeNull();
    expect(normalizeId("https://remoteok.com@evil.io/remote-jobs/1137572")).toBeNull();
    expect(normalizeId("hello")).toBeNull();
  });
});
