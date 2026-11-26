import { describe, expect, test } from "bun:test";
import { join } from "node:path";
import { FIXTURES, html, parseJSON, parsedStderr, rss, runCLI, runWithServer } from "./helpers";

const feed = await Bun.file(join(FIXTURES, "feed.rss")).text();
const page = await Bun.file(join(FIXTURES, "job-page.html")).text();

type Out = { meta: { count: number; page: number; total: number; categories: string[] }; results: Array<Record<string, unknown>> };

describe("search (offline, local server)", () => {
  test("default category reads the five dev feeds, dedupes, and returns the contract shape", async () => {
    const { result, requests } = await runWithServer(["search"], () => rss(feed));
    const out = parseJSON<Out>(result);
    expect(result.stderr).toBe("");
    expect(requests.map((u) => u.pathname)).toEqual([
      "/categories/remote-programming-jobs.rss",
      "/categories/remote-full-stack-programming-jobs.rss",
      "/categories/remote-back-end-programming-jobs.rss",
      "/categories/remote-front-end-programming-jobs.rss",
      "/categories/remote-devops-sysadmin-jobs.rss",
    ]);
    expect(out.meta).toMatchObject({ count: 4, page: 1, total: 4 });
    expect(out.results[0]).toEqual({
      id: "knack-cloud-engineer-1",
      title: "Cloud Engineer",
      company: "Knack",
      location: "Anywhere in the World",
      date: "2026-11-10",
      url: "https://weworkremotely.com/remote-jobs/knack-cloud-engineer-1",
      category: "DevOps and Sysadmin",
      type: "Full-Time",
      skills: null,
    });
  });

  test("--query filters client-side; --category all reads one feed", async () => {
    const { result, requests } = await runWithServer(["search", "-q", "fraud", "--category", "all"], () => rss(feed));
    const out = parseJSON<Out>(result);
    expect(requests.map((u) => u.pathname)).toEqual(["/remote-jobs.rss"]);
    expect(out.results.map((r) => r.id)).toEqual(["clover-health-director-ai-enabled-fraud-prevention-investigations"]);
  });

  test("--region keeps matching regions only", async () => {
    const { result } = await runWithServer(["search", "--category", "all", "-r", "latin america"], () => rss(feed));
    expect(parseJSON<Out>(result).results.map((r) => r.location)).toEqual(["Latin America Only"]);
  });

  test("--page past the end is empty, --limit caps", async () => {
    const p2 = parseJSON<Out>((await runWithServer(["search", "--category", "all", "--page", "2"], () => rss(feed))).result);
    expect(p2.meta).toMatchObject({ count: 0, page: 2, total: 4 });
    const lim = parseJSON<Out>((await runWithServer(["search", "--category", "all", "-n", "1"], () => rss(feed))).result);
    expect(lim.results).toHaveLength(1);
  });

  test("table and plain formats render", async () => {
    const table = (await runWithServer(["search", "--category", "all", "--format", "table"], () => rss(feed))).result;
    expect(table.exitCode).toBe(0);
    expect(table.stdout).toContain("knack-cloud-engineer-1");
    const plain = (await runWithServer(["search", "--category", "all", "--format", "plain"], () => rss(feed))).result;
    expect(plain.stdout).toContain("id: knack-cloud-engineer-1");
  });

  test("a non-RSS response is an error, not an empty result", async () => {
    const { result } = await runWithServer(["search", "--category", "all"], () => html("<html>blocked</html>"));
    expect(result.exitCode).toBe(1);
    expect(result.stdout).toBe("");
    expect(parsedStderr(result.stderr).code).toBe("SEARCH_FAILED");
  });
});

describe("detail (offline, local server)", () => {
  test("fetches the job page and prints readable text", async () => {
    const { result, requests } = await runWithServer(["detail", "https://weworkremotely.com/remote-jobs/knack-cloud-engineer-1", "--format", "plain"], () => html(page));
    expect(result.exitCode).toBe(0);
    expect(requests.map((u) => u.pathname)).toEqual(["/remote-jobs/knack-cloud-engineer-1"]);
    expect(result.stdout.split("\n")[0]).toBe("Cloud Engineer");
    expect(result.stdout).toContain("Knack · Anywhere in the World");
    expect(result.stdout).not.toMatch(/<\/?(p|li|ul|strong|div)>/);
  });

  test("json detail carries the contract fields", async () => {
    const { result } = await runWithServer(["detail", "knack-cloud-engineer-1"], () => html(page));
    expect(parseJSON<Record<string, unknown>>(result)).toMatchObject({ id: "knack-cloud-engineer-1", title: "Cloud Engineer", company: "Knack", date: "2026-11-10" });
  });

  test("a redirect to the homepage (removed job) exits 1 with NOT_FOUND", async () => {
    const { result } = await runWithServer(["detail", "gone-job-1"], (url) =>
      url.pathname === "/" ? html("<html><body>Home</body></html>") : new Response(null, { status: 301, headers: { Location: "/" } }),
    );
    expect(result.exitCode).toBe(1);
    expect(parsedStderr(result.stderr).code).toBe("NOT_FOUND");
  });

  test("404 exits 1 with NOT_FOUND", async () => {
    const { result } = await runWithServer(["detail", "gone-job-1"], () => new Response("", { status: 404 }));
    expect(result.exitCode).toBe(1);
    expect(parsedStderr(result.stderr).code).toBe("NOT_FOUND");
  });
});

describe("argument validation (no network)", () => {
  const cases: Array<[string[], string]> = [
    [["search", "--bogus", "x"], "UNKNOWN_FLAG"],
    [["search", "-x", "x"], "UNKNOWN_FLAG"],
    [["search", "--location", "Argentina"], "UNKNOWN_FLAG"],
    [["search", "-q"], "BAD_ARG"],
    [["search", "-q", "  "], "BAD_ARG"],
    [["search", "-q", '""'], "BAD_ARG"],
    [["search", "--category", "python"], "BAD_ARG"],
    [["search", "--region", "--limit", "3"], "BAD_ARG"],
    [["search", "--format", "xml"], "BAD_ARG"],
    [["search", "--page", "1.5"], "BAD_ARG"],
    [["search", "--limit", "0"], "BAD_ARG"],
    [["search", "--jobage", "7days"], "BAD_ARG"],
    [["search", "python"], "BAD_ARG"],
    [["detail"], "NO_ID"],
    [["detail", "knack-cloud-engineer-1", "--format", "table"], "BAD_ARG"],
    [["detail", "https://evil.com/remote-jobs/knack-cloud-engineer-1"], "BAD_ID"],
    [["frobnicate"], "BAD_CMD"],
  ];
  for (const [args, code] of cases) {
    test(`${args.join(" ") || "(none)"} -> ${code}`, async () => {
      const result = await runCLI(args);
      expect(result.exitCode).toBe(1);
      expect(result.stdout).toBe("");
      expect(parsedStderr(result.stderr).code).toBe(code);
    });
  }

  test("--help prints usage and exits 0", async () => {
    const result = await runCLI(["search", "--help"]);
    expect(result.exitCode).toBe(0);
    expect(result.stdout).toContain("USAGE");
  });
});
