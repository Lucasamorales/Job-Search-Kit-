import { describe, expect, test } from "bun:test";
import { join } from "node:path";
import {
  decodeHtmlEntities,
  htmlToText,
  locationLabel,
  normalizeId,
  parseJobDetail,
  parseSearchResponse,
  toResult,
  withinDays,
} from "../src/helpers";
import { buildUrl } from "../src/commands/search";
import { FIXTURES } from "./helpers";

const searchBody = await Bun.file(join(FIXTURES, "search-response.json")).json();
const detailBody = await Bun.file(join(FIXTURES, "detail-response.json")).json();

describe("search response mapping", () => {
  const page = parseSearchResponse(searchBody);
  const rows = page.jobs.map(toResult);

  test("reads the total and every job", () => {
    expect(page.total).toBe(308);
    expect(rows).toHaveLength(3);
  });

  test("each result carries the contract fields", () => {
    for (const r of rows) {
      expect(r).not.toBeNull();
      for (const key of ["id", "title", "company", "location", "date", "url"]) expect(r).toHaveProperty(key);
      expect(r!.date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
      expect(r!.url.startsWith("https://himalayas.app/companies/")).toBe(true);
    }
  });

  test("id is <company>/<slug> from the guid; url and applyUrl are kept apart", () => {
    const r = rows[0]!;
    expect(r.id).toBe("micro1/aerodynamics-expert-msc-or-phd");
    expect(r.url).toBe("https://himalayas.app/companies/micro1/jobs/aerodynamics-expert-msc-or-phd");
    expect(r.applyUrl).toContain("utm_source=api");
  });

  test("an empty country list reads as Anywhere; a long list is capped but kept in full", () => {
    expect(rows[0]!.location).toBe("Anywhere");
    expect(rows[0]!.locationRestrictions).toEqual([]);
    const latam = rows[1]!;
    expect(latam.locationRestrictions).toContain("Argentina");
    expect(latam.location).toContain("Argentina");
  });

  test("a malformed job is skipped rather than breaking the page", () => {
    expect(toResult({ title: "No guid" })).toBeNull();
    expect(toResult({ guid: "https://himalayas.app/companies/a/jobs/b" })).toBeNull();
  });

  test("a body without a jobs array is an error", () => {
    expect(() => parseSearchResponse({ ok: false })).toThrow();
  });
});

describe("detail mapping", () => {
  test("description becomes readable text with list items on their own lines", () => {
    const job = parseJobDetail(detailBody)!;
    expect(job.id).toBe("lemon-io/senior-react-native-developer-5321943776");
    expect(job.description).not.toMatch(/<[a-z]/i);
    expect(job.description).toContain("Lemon.io");
    expect(job.timezoneRestrictions.length).toBeGreaterThan(0);
    expect(job.isActive).toBe(true);
  });

  test("a body without a job is null", () => {
    expect(parseJobDetail({ ok: false })).toBeNull();
  });
});

describe("normalizeId", () => {
  test.each([
    ["motum/senior-full-stack-engineer-7533605446", "motum/senior-full-stack-engineer-7533605446"],
    ["https://himalayas.app/companies/motum/jobs/senior-full-stack-engineer", "motum/senior-full-stack-engineer"],
    ["himalayas.app/companies/motum/jobs/x-1/", "motum/x-1"],
    ["https://himalayas.app/companies/micro1/jobs/ml-engineer?utm_source=api", "micro1/ml-engineer"],
    ["https://himalayas.app/jobs/api/companies/linear/jobs/senior-product-engineer", "linear/senior-product-engineer"],
  ])("accepts %s", (input, expected) => {
    expect(normalizeId(input)).toBe(expected);
  });

  test.each([
    "https://evil.com/companies/a/jobs/b",
    "https://himalayas.app.evil.io/companies/a/jobs/b",
    "https://himalayas.app@evil.io/companies/a/jobs/b",
    "https://himalayas.app/apply/a/b",
    "example.com/b",
    "just-a-slug",
    "",
  ])("rejects %s", (input) => {
    expect(normalizeId(input)).toBeNull();
  });
});

describe("helpers", () => {
  test("locationLabel caps long lists", () => {
    const many = Array.from({ length: 12 }, (_, i) => `C${i}`);
    expect(locationLabel(many)).toBe("C0, C1, C2, C3, C4, C5, C6, C7 … +4 more");
    expect(locationLabel(["Argentina", "Brazil"])).toBe("Argentina, Brazil");
  });

  test("entities decode in one pass", () => {
    expect(decodeHtmlEntities("a &amp;lt;b&amp;gt; &rsquo; &#233; &#x1F600;")).toBe("a &lt;b&gt; ’ é 😀");
  });

  test("htmlToText keeps paragraph and list structure", () => {
    expect(htmlToText("<p>One &amp; two</p><ul><li><p>A</p></li><li><p>B</p></li></ul>")).toBe("One & two\n\n- A\n- B");
  });

  test("withinDays compares pubDate (unix seconds) with now", () => {
    const now = Date.UTC(2026, 10, 10);
    expect(withinDays({ pubDate: now / 1000 - 86400 }, 2, now)).toBe(true);
    expect(withinDays({ pubDate: now / 1000 - 5 * 86400 }, 2, now)).toBe(false);
    expect(withinDays({}, 2, now)).toBe(false);
  });

  test("buildUrl maps flags to API params; --jobage forces sort=recent", () => {
    const u = new URL(buildUrl({ query: "full stack", country: "AR", page: 2, jobage: 7, format: "json" }));
    expect(u.pathname).toBe("/jobs/api/search");
    expect(u.searchParams.get("q")).toBe("full stack");
    expect(u.searchParams.get("country")).toBe("AR");
    expect(u.searchParams.get("sort")).toBe("recent");
    expect(u.searchParams.get("page")).toBe("2");
    const v = new URL(buildUrl({ query: "x", sort: "relevant", jobage: 7, page: 1, format: "json" }));
    expect(v.searchParams.get("sort")).toBe("relevant");
    expect(v.searchParams.has("page")).toBe(false);
  });
});
