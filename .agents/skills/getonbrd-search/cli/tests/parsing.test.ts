import { describe, expect, test } from "bun:test";
import { join } from "node:path";
import {
  companyIdFromPage,
  descriptionOf,
  epochToDate,
  hiddenClasses,
  htmlToText,
  normalizeId,
  parseJob,
  parseJobPage,
  type ApiList,
} from "../src/helpers";

const fixture = (name: string) => Bun.file(join(import.meta.dir, "fixtures", name));

describe("parseJob (search API fixture: query=python, country_code=ar)", () => {
  test("maps the contract fields from the expanded API record", async () => {
    const body = (await fixture("search-python-ar.json").json()) as ApiList;
    const jobs = body.data!.map((j) => parseJob(j));
    expect(jobs).toHaveLength(3);
    expect(jobs[0]).toMatchObject({
      id: "senior-ai-full-stack-engineer-common-forge-ventures-remote",
      title: "Senior AI / Full-Stack Engineer",
      company: "Common Forge Ventures",
      location: "Remote (Central America, South America)",
      date: "2026-11-10",
      url: "https://www.getonbrd.com/jobs/senior-ai-full-stack-engineer-common-forge-ventures-remote",
      remoteModality: "remote_local",
      seniority: "Senior",
      modality: "Full time",
    });
    expect(jobs[1].location).toContain("Argentina");
    // Every contract key is present (null, never omitted).
    for (const j of jobs) {
      for (const k of ["id", "title", "company", "location", "date", "url"]) expect(k in j).toBe(true);
      expect(j).not.toHaveProperty("description");
    }
  });

  test("withDescription adds the posting text, sections in page order", async () => {
    const body = (await fixture("search-python-ar.json").json()) as ApiList;
    const job = parseJob(body.data![0], true);
    expect(job.description).toContain("Common Forge has been developing custom software");
    expect(job.description).toMatch(/\n- /);
    expect(job.description).not.toMatch(/<[a-z]/i);
  });
});

describe("descriptionOf", () => {
  test("joins headline + section text and skips empty sections", () => {
    const text = descriptionOf({
      projects: "<p>Intro &amp; context</p>",
      functions_headline: "What you'll do",
      functions: "<ul><li>Build</li><li>Ship</li></ul>",
      description_headline: "Requirements",
      description: "",
    });
    expect(text).toBe("Intro & context\n\nWhat you'll do\n- Build\n- Ship");
  });
});

describe("epochToDate", () => {
  test("converts epoch seconds and rejects junk", () => {
    expect(epochToDate(1794336455)).toBe("2026-11-10");
    expect(epochToDate("1794336455")).toBe("2026-11-10");
    expect(epochToDate(null)).toBeNull();
    expect(epochToDate("soon")).toBeNull();
  });
});

describe("normalizeId", () => {
  test("accepts slugs and getonbrd.com job URLs", () => {
    expect(normalizeId("dev-ops-cumplo-santiago")).toBe("dev-ops-cumplo-santiago");
    expect(normalizeId("https://www.getonbrd.com/jobs/dev-ops-cumplo-santiago")).toBe("dev-ops-cumplo-santiago");
    expect(normalizeId("https://www.getonbrd.com/jobs/programming/dev-ops-cumplo-santiago?ref=x")).toBe(
      "dev-ops-cumplo-santiago",
    );
    expect(normalizeId("www.getonbrd.com/empleos/programacion/dev-ops-cumplo-santiago")).toBe(
      "dev-ops-cumplo-santiago",
    );
  });

  test("rejects other hosts, look-alikes and non-job paths", () => {
    expect(normalizeId("https://job-boards.greenhouse.io/acme/jobs/123")).toBeNull();
    expect(normalizeId("https://getonbrd.com.evil.io/jobs/dev-ops-cumplo-santiago")).toBeNull();
    expect(normalizeId("https://getonbrd.com@evil.io/jobs/dev-ops-cumplo-santiago")).toBeNull();
    expect(normalizeId("https://www.getonbrd.com/companies/cumplo")).toBeNull();
    expect(normalizeId("not a slug!")).toBeNull();
  });
});

describe("job page (detail fallback)", () => {
  test("finds the company id the page links to", async () => {
    expect(companyIdFromPage(await fixture("job-page-excerpt.html").text())).toBe("cumplo");
  });

  test("collects classes the page's inline styles push off-screen", async () => {
    const classes = hiddenClasses(await fixture("job-page-excerpt.html").text());
    expect(classes.has("t74994b70")).toBe(true);
    expect(classes.has("a761c4f91")).toBe(true);
    expect(classes.has("gb-rich-txt")).toBe(false);
  });

  test("parses microdata and the job body without the off-screen watermark lines", async () => {
    const job = parseJobPage(await fixture("job-page-excerpt.html").text(), "dev-ops-cumplo-santiago");
    expect(job).toMatchObject({
      id: "dev-ops-cumplo-santiago",
      title: "DevOps",
      company: "Cumplo",
      location: "Santiago, CL",
      date: "2026-11-10",
      url: "https://www.getonbrd.com/jobs/programming/dev-ops-cumplo-santiago",
      companyUrl: "https://www.getonbrd.com/companies/cumplo",
      source: "page",
    });
    expect(job.description).toContain("Funciones del cargo\n\n- Garantizar la seguridad");
    expect(job.description).not.toMatch(/Apply only from getonbrd|GETONBRD Job ID/);
  });
});

describe("htmlToText", () => {
  test("keeps list items on their own lines without blank lines between them", () => {
    expect(htmlToText("<p>Intro</p><ul><li>One</li><li>Two</li></ul><p>Outro</p>")).toBe(
      "Intro\n\n- One\n- Two\n\nOutro",
    );
  });
});
