import { describe, expect, test } from "bun:test";
import { join } from "node:path";
import {
  compileQuery,
  matchesQuery,
  matchesRegion,
  mergeItems,
  normalizeId,
  parseFeed,
  parseJobPage,
  resolveCategories,
  splitTitle,
  type FeedItem,
} from "../src/helpers";
import { filterItems } from "../src/commands/search";
import { FIXTURES } from "./helpers";

const feed = await Bun.file(join(FIXTURES, "feed.rss")).text();
const page = await Bun.file(join(FIXTURES, "job-page.html")).text();
const items = parseFeed(feed);

describe("RSS parsing", () => {
  test("parses every item with the contract fields", () => {
    expect(items).toHaveLength(4);
    for (const it of items) {
      for (const key of ["id", "title", "company", "location", "date", "url"]) expect(it).toHaveProperty(key);
      expect(it.date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
      expect(it.url).toBe(`https://weworkremotely.com/remote-jobs/${it.id}`);
    }
  });

  test("splits 'Company: Role' and decodes the XML layer of titles", () => {
    expect(items[0]).toMatchObject({ id: "knack-cloud-engineer-1", company: "Knack", title: "Cloud Engineer", location: "Anywhere in the World", date: "2026-11-10" });
    expect(items[1].company).toBe("Clover Health");
    expect(items[1].title).toBe("Director, AI-Enabled Fraud Prevention & Investigations");
    expect(items[2]).toMatchObject({ company: "Fivetran", title: "Global Alliance Lead, Capgemini" });
  });

  test("tolerates both feed schemas: all-feed extras present, category feed without them", () => {
    expect(items[0].type).toBe("Full-Time");
    expect(items[0].skills).toBeNull(); // <skills></skills>
    expect(items[3].skills).toBe("Video Editing and Social Media Content");
    expect(items[1].type).toBeNull(); // the programming feed (this item's source) carries no <type>
  });

  test("description becomes visible text with entities decoded", () => {
    const text = items[0].descriptionText;
    expect(text).not.toMatch(/<\/?[a-z]/i);
    expect(text).not.toMatch(/&(amp|lt|gt|nbsp);/);
    expect(text.length).toBeGreaterThan(50);
  });

  test("a malformed item is skipped, not fatal", () => {
    const broken = feed.replace("<item>", "<item><title>No link here</title></item><item>");
    expect(parseFeed(broken)).toHaveLength(4);
  });

  test("splitTitle keeps a colon-free title whole", () => {
    expect(splitTitle("Just a title")).toEqual({ company: null, title: "Just a title" });
  });

  test("mergeItems dedupes across feeds and sorts newest first", () => {
    const merged = mergeItems([items, items.slice(0, 2)]);
    expect(merged).toHaveLength(4);
    const ts = merged.map((i) => i.timestamp!);
    expect([...ts].sort((a, b) => b - a)).toEqual(ts);
  });
});

describe("client-side query", () => {
  const item = (title: string, description = ""): FeedItem => ({
    id: "x-1", title, company: "Acme", location: "Anywhere in the World", date: null, url: "", category: "Full-Stack Programming",
    type: null, skills: null, timestamp: 0, descriptionText: description,
  });
  const q = (query: string, it: FeedItem) => matchesQuery(it, compileQuery(query));

  test("bare words must all match, in any order", () => {
    expect(q("engineer senior", item("Senior Software Engineer"))).toBe(true);
    expect(q("engineer python", item("Senior Software Engineer"))).toBe(false);
  });

  test("whole words only: 'ai' does not match 'email' or 'maintain'", () => {
    expect(q("ai", item("Email Engineer", "maintain things"))).toBe(false);
    expect(q("ai", item("AI-Enabled Fraud Lead"))).toBe(true);
  });

  test("hyphens count as spaces: 'full stack' matches 'Full-Stack'", () => {
    expect(q("full stack", item("Senior Full-Stack Developer"))).toBe(true);
    expect(q("fullstack", item("Senior Full-Stack Developer"))).toBe(false);
  });

  test("double quotes make an exact phrase, word order included", () => {
    expect(q('"software engineer"', item("Senior Software Engineer"))).toBe(true);
    expect(q('"engineer software"', item("Senior Software Engineer"))).toBe(false);
    expect(q('"software engineer"', item("Software Platform Engineer"))).toBe(false);
  });

  test("single quotes are ignored", () => {
    expect(q("'software engineer'", item("Engineer, Software"))).toBe(true);
  });

  test("uppercase OR separates alternatives; lowercase or is a word", () => {
    expect(q("golang OR python", item("Python Developer"))).toBe(true);
    expect(q("golang or python", item("Python Developer"))).toBe(false);
  });

  test("the category label is not searched (every full-stack feed item carries it)", () => {
    expect(q("full stack", item("Data Analyst"))).toBe(false);
  });

  test("regex metacharacters are literal", () => {
    expect(q("c++", item("C++ Engineer"))).toBe(true);
    expect(q("node.js", item("Nodexjs Engineer"))).toBe(false);
  });

  test("--region matches any comma-separated substring", () => {
    expect(matchesRegion(items[3], ["anywhere", "latin america"])).toBe(true);
    expect(matchesRegion(items[3], ["usa"])).toBe(false);
    expect(matchesRegion(items[3], [])).toBe(true);
  });

  test("filterItems applies --jobage against pubDate", () => {
    const now = Date.UTC(2026, 10, 11);
    const kept = filterItems(items, { categories: ["all"], regions: [], jobage: 3, page: 1, format: "json" }, now);
    expect(kept.map((i) => i.id).sort()).toEqual(["advantage-hq-senior-video-editor", "knack-cloud-engineer-1"]);
  });
});

describe("categories", () => {
  test("dev expands to the programming feeds; duplicates collapse", () => {
    expect(resolveCategories("dev,full-stack")).toEqual(["programming", "full-stack", "back-end", "front-end", "devops"]);
    expect(resolveCategories("all")).toEqual(["all"]);
  });
  test("unknown category throws", () => {
    expect(() => resolveCategories("python")).toThrow(/unknown category/);
  });
});

describe("normalizeId", () => {
  test.each([
    ["knack-cloud-engineer-1", "knack-cloud-engineer-1"],
    ["https://weworkremotely.com/remote-jobs/knack-cloud-engineer-1", "knack-cloud-engineer-1"],
    ["weworkremotely.com/remote-jobs/knack-cloud-engineer-1/", "knack-cloud-engineer-1"],
    ["https://www.weworkremotely.com/remote-jobs/knack-cloud-engineer-1?utm=x", "knack-cloud-engineer-1"],
  ])("accepts %s", (input, expected) => {
    expect(normalizeId(input)).toBe(expected);
  });
  test.each([
    "https://evil.com/remote-jobs/knack-cloud-engineer-1",
    "https://weworkremotely.com.evil.io/remote-jobs/x-1",
    "https://weworkremotely.com@evil.io/remote-jobs/x-1",
    "https://weworkremotely.com/categories/remote-design-jobs",
    "https://app.opentrain.ai/api/out/abc",
    "knack",
    "",
  ])("rejects %s", (input) => {
    expect(normalizeId(input)).toBeNull();
  });
});

describe("job page parsing", () => {
  test("extracts title, company, region, dates and a readable description", () => {
    const job = parseJobPage(page, "knack-cloud-engineer-1")!;
    expect(job).toMatchObject({
      id: "knack-cloud-engineer-1",
      title: "Cloud Engineer",
      company: "Knack",
      location: "Anywhere in the World",
      date: "2026-11-10",
      validThrough: "2026-12-10",
      employmentType: "Full-Time",
      category: "DevOps and Sysadmin",
      url: "https://weworkremotely.com/remote-jobs/knack-cloud-engineer-1",
    });
    expect(job.description).toContain("Role Overview");
    expect(job.description).toContain("Nested block.");
    expect(job.description).not.toMatch(/<\/?[a-z]/i);
  });

  test("a page with no posting returns null", () => {
    expect(parseJobPage("<html><body>Home</body></html>", "x-1")).toBeNull();
  });
});
