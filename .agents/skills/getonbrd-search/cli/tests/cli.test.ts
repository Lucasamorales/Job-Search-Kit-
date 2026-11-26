import { describe, expect, test } from "bun:test";
import { join } from "node:path";
import { buildUrl } from "../src/commands/search";
import { EXPAND } from "../src/helpers";
import { parseJSON, runCLI, runCLIWithRoutes } from "./helpers";

const fixture = (name: string) => Bun.file(join(import.meta.dir, "fixtures", name)).text();

const searchUrl = buildUrl({
  query: "python",
  country: "ar",
  remote: false,
  page: 1,
  format: "json",
  withDescription: false,
});
const pageUrl = "https://www.getonbrd.com/jobs/dev-ops-cumplo-santiago";
const companyUrl =
  "https://www.getonbrd.com/api/v0/companies/cumplo/jobs?" +
  new URLSearchParams({ per_page: "100", page: "1", expand: EXPAND }).toString();

interface SearchOut {
  meta: { count: number; page: number; totalPages: number | null };
  results: Array<Record<string, unknown>>;
}

describe("search (fixture-served)", () => {
  test("sends the documented API request and emits the contract JSON", async () => {
    expect(searchUrl).toContain("https://www.getonbrd.com/api/v0/search/jobs?query=python&country_code=ar");
    const res = await runCLIWithRoutes(["search", "-q", "python", "--country", "AR"], [
      { url: searchUrl, body: await fixture("search-python-ar.json"), contentType: "application/json" },
    ]);
    const out = parseJSON<SearchOut>(res);
    expect(res.hits).toEqual([searchUrl]);
    expect(out.meta).toMatchObject({ count: 3, page: 1, totalPages: 8 });
    expect(out.results[0]).toMatchObject({
      id: "senior-ai-full-stack-engineer-common-forge-ventures-remote",
      title: "Senior AI / Full-Stack Engineer",
      company: "Common Forge Ventures",
      url: "https://www.getonbrd.com/jobs/senior-ai-full-stack-engineer-common-forge-ventures-remote",
    });
  });

  test("--limit caps results and --format table keeps the full id", async () => {
    const res = await runCLIWithRoutes(["search", "-q", "python", "--country", "ar", "--limit", "1", "--format", "table"], [
      { url: searchUrl, body: await fixture("search-python-ar.json"), contentType: "application/json" },
    ]);
    expect(res.exitCode).toBe(0);
    const rows = res.stdout.split("\n").slice(2);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toContain("senior-ai-full-stack-engineer-common-forge-ventures-remote");
  });

  test("--remote and --remote remote both send remote=true", async () => {
    const url = buildUrl({ query: "python", remote: true, page: 1, format: "json", withDescription: false });
    expect(url).toContain("query=python&remote=true&");
    const body = await fixture("search-python-ar.json");
    for (const args of [["--remote"], ["--remote", "remote"]]) {
      const res = await runCLIWithRoutes(["search", "-q", "python", ...args], [{ url, body, contentType: "application/json" }]);
      expect(res.exitCode).toBe(0);
      expect(res.hits).toEqual([url]);
    }
  });

  test("an API error is reported on stderr with exit 1", async () => {
    const res = await runCLIWithRoutes(["search", "-q", "python", "--country", "ar"], [
      {
        url: searchUrl,
        status: 422,
        body: JSON.stringify({ message: "Localization conflict.", code: "unprocessable_content" }),
        contentType: "application/json",
      },
    ]);
    expect(res.exitCode).toBe(1);
    expect(res.stdout).toBe("");
    const err = JSON.parse(res.stderr);
    expect(err.code).toBe("SEARCH_FAILED");
    expect(err.error).toContain("Localization conflict.");
  });
});

describe("detail (fixture-served)", () => {
  test("reads the job from the company's public job list", async () => {
    const res = await runCLIWithRoutes(["detail", "https://www.getonbrd.com/jobs/programming/dev-ops-cumplo-santiago"], [
      { url: pageUrl, body: await fixture("job-page-excerpt.html") },
      { url: companyUrl, body: await fixture("company-cumplo-jobs.json"), contentType: "application/json" },
    ]);
    const job = parseJSON<Record<string, unknown>>(res);
    expect(res.hits).toEqual([pageUrl, companyUrl]);
    expect(job).toMatchObject({
      id: "dev-ops-cumplo-santiago",
      title: "DevOps",
      company: "Cumplo",
      location: "Santiago, Chile · Hybrid",
      source: "api",
      companyUrl: "https://www.getonbrd.com/companies/cumplo",
    });
    expect(job.description).toContain("Funciones del cargo\n- Garantizar la seguridad");
  });

  test("falls back to the page markup when the company list lacks the job", async () => {
    const res = await runCLIWithRoutes(["detail", "dev-ops-cumplo-santiago", "--format", "plain"], [
      { url: pageUrl, body: await fixture("job-page-excerpt.html") },
      {
        url: companyUrl,
        body: JSON.stringify({ data: [], meta: { page: 1, per_page: 100, total_pages: 1 } }),
        contentType: "application/json",
      },
    ]);
    expect(res.exitCode).toBe(0);
    expect(res.stdout.split("\n")[0]).toBe("DevOps");
    expect(res.stdout).toContain("Cumplo · Santiago, CL");
    expect(res.stdout).not.toMatch(/Apply only from getonbrd|GETONBRD Job ID/);
  });

  test("a 404 page is NOT_FOUND", async () => {
    const res = await runCLIWithRoutes(["detail", "dev-ops-cumplo-santiago"], [
      { url: pageUrl, body: "", status: 404 },
    ]);
    expect(res.exitCode).toBe(1);
    expect(JSON.parse(res.stderr).code).toBe("NOT_FOUND");
  });
});

describe("argument validation (no requests)", () => {
  const cases: Array<[string, string[], string]> = [
    ["bogus flag", ["search", "-q", "python", "--bogus", "x"], "UNKNOWN_FLAG"],
    ["no filter at all", ["search"], "NO_QUERY"],
    ["empty query", ["search", "-q", ""], "BAD_ARG"],
    ["stray positional", ["search", "python"], "BAD_ARG"],
    ["remote + country", ["search", "-q", "python", "--remote", "--country", "ar"], "CONFLICTING_FILTERS"],
    ["remote with a mode other than remote", ["search", "-q", "python", "--remote", "hybrid"], "BAD_ARG"],
    ["bad country", ["search", "-q", "python", "--country", "argentina"], "BAD_ARG"],
    ["bad format", ["search", "-q", "python", "--format", "xml"], "BAD_ARG"],
    ["fractional jobage", ["search", "-q", "python", "--jobage", "0.5"], "BAD_ARG"],
    ["zero page", ["search", "-q", "python", "--page", "0"], "BAD_ARG"],
    ["detail without id", ["detail"], "NO_ID"],
    ["detail foreign host", ["detail", "https://job-boards.greenhouse.io/acme/jobs/1"], "BAD_ID"],
    ["detail bad format", ["detail", "dev-ops-cumplo-santiago", "--format", "table"], "BAD_ARG"],
    ["unknown command", ["apply", "x"], "BAD_CMD"],
  ];
  for (const [name, args, code] of cases) {
    test(`${name} -> exit 1, ${code} on stderr`, async () => {
      const res = await runCLI(args);
      expect(res.exitCode).toBe(1);
      expect(res.stdout).toBe("");
      expect(JSON.parse(res.stderr).code).toBe(code);
    });
  }
});
