import { afterEach, describe, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { startFixtureServer, type FixtureServer } from "./helpers";

// End-to-end through the real CLI with a fetch preload: remotive.com requests go
// to a local server serving the captured fixtures, anything else throws. No test
// here can reach the live portal.

const FEED = readFileSync(join(import.meta.dir, "fixtures/feed.json"), "utf8");
const PAGE = readFileSync(join(import.meta.dir, "fixtures/job-page.html"), "utf8");

let server: FixtureServer | null = null;
afterEach(() => {
  server?.stop();
  server = null;
});

function portal(): FixtureServer {
  server = startFixtureServer((url) => {
    if (url.pathname === "/api/remote-jobs") return new Response(FEED, { headers: { "content-type": "application/json" } });
    if (/-2086540$/.test(url.pathname)) return new Response(PAGE, { headers: { "content-type": "text/html" } });
    return new Response("not found", { status: 404 });
  });
  return server;
}

function stderrJSON(stderr: string): { error: string; code: string } {
  return JSON.parse(stderr);
}

describe("search", () => {
  test("returns the contract shape with the fixture's job, from one bare feed request", async () => {
    const s = portal();
    const r = await s.run(["search", "-q", "full stack", "--format", "json"]);
    expect(r.exitCode).toBe(0);
    expect(r.stderr).toBe("");
    const out = JSON.parse(r.stdout);
    expect(out.meta).toMatchObject({ page: 1, source: "Remotive", cached: false });
    expect(out.meta.count).toBe(out.results.length);
    const job = out.results.find((j: { id: string }) => j.id === "2091165");
    expect(job).toMatchObject({
      title: "Full-Stack Developer",
      company: "Fluence International, Inc.",
      location: "Worldwide",
      date: "2026-10-29",
      url: "https://remotive.com/remote-jobs/software-development/full-stack-developer-2091165",
    });
    // The API ignores search/category/limit, so the CLI asks for the bare feed.
    expect(s.requests).toHaveLength(1);
    expect(s.requests[0].pathname).toBe("/api/remote-jobs");
    expect(s.requests[0].search).toBe("");
  });

  test("a second search within the TTL is served from the cache with no request", async () => {
    const s = portal();
    expect((await s.run(["search", "-q", "python"])).exitCode).toBe(0);
    const r = await s.run(["search", "--region", "latam"]);
    expect(r.exitCode).toBe(0);
    expect(JSON.parse(r.stdout).meta.cached).toBe(true);
    expect(s.requests).toHaveLength(1);
  });

  test("parallel searches on a cold cache share one feed request", async () => {
    server = startFixtureServer(async () => {
      await new Promise((r) => setTimeout(r, 400));
      return new Response(FEED, { headers: { "content-type": "application/json" } });
    });
    const s = server;
    const runs = await Promise.all([
      s.run(["search", "-q", "python"]),
      s.run(["search", "-q", "full stack"]),
      s.run(["search", "--region", "latam"]),
    ]);
    for (const r of runs) expect(r.exitCode).toBe(0);
    expect(s.requests).toHaveLength(1);
  });

  test("REMOTIVE_CACHE_TTL_MINUTES=0 disables the cache", async () => {
    const s = portal();
    await s.run(["search"], { REMOTIVE_CACHE_TTL_MINUTES: "0" });
    await s.run(["search"], { REMOTIVE_CACHE_TTL_MINUTES: "0" });
    expect(s.requests).toHaveLength(2);
  });

  test("table and plain output name Remotive as the source", async () => {
    const s = portal();
    const table = await s.run(["search", "-q", "full stack", "--format", "table"]);
    expect(table.exitCode).toBe(0);
    expect(table.stdout).toContain("Full-Stack Developer");
    expect(table.stdout).toContain("Source: Remotive");
    const plain = await s.run(["search", "-q", "full stack", "--format", "plain"]);
    expect(plain.stdout).toContain("https://remotive.com/remote-jobs/software-development/full-stack-developer-2091165");
  });

  test("an unknown flag exits 1 with a JSON error on stderr and nothing on stdout", async () => {
    const s = portal();
    const r = await s.run(["search", "--location", "Argentina"]);
    expect(r.exitCode).toBe(1);
    expect(r.stdout).toBe("");
    expect(stderrJSON(r.stderr).code).toBe("UNKNOWN_FLAG");
    expect(s.requests).toHaveLength(0);
  });

  test.each([
    [["search", "-q"]],
    [["search", "--region", ""]],
    [["search", "--limit", "0"]],
    [["search", "--page", "1.5"]],
    [["search", "--format", "csv"]],
  ])("bad value %p exits 1 with BAD_ARG", async (args) => {
    const s = portal();
    const r = await s.run(args);
    expect(r.exitCode).toBe(1);
    expect(stderrJSON(r.stderr).code).toBe("BAD_ARG");
    expect(s.requests).toHaveLength(0);
  });
});

describe("detail", () => {
  test("a job in the cached feed is answered with no further request", async () => {
    const s = portal();
    await s.run(["search", "-q", "full stack"]);
    const r = await s.run(["detail", "2091165", "--format", "json"]);
    expect(r.exitCode).toBe(0);
    const job = JSON.parse(r.stdout);
    expect(job).toMatchObject({ id: "2091165", title: "Full-Stack Developer", via: "feed", source: "Remotive" });
    expect(job.description).toContain("Full-Stack Developer");
    expect(s.requests).toHaveLength(1);
  });

  test("a job no longer in the feed falls back to its remotive.com page", async () => {
    const s = portal();
    const r = await s.run(["detail", "2086540", "--format", "plain"]);
    expect(r.exitCode).toBe(0);
    expect(r.stdout).toContain("Inside Sales Contractor");
    expect(r.stdout).toContain("Source: Remotive");
    expect(s.requests.map((u) => u.pathname)).toEqual([
      "/api/remote-jobs",
      "/remote-jobs/software-development/job-2086540",
    ]);
  });

  test("an unknown id is NOT_FOUND", async () => {
    const s = portal();
    const r = await s.run(["detail", "999999"]);
    expect(r.exitCode).toBe(1);
    expect(stderrJSON(r.stderr).code).toBe("NOT_FOUND");
  });

  test("a URL on another host is rejected before any request", async () => {
    const s = portal();
    const r = await s.run(["detail", "https://apply.example.com/remote-jobs/x/y-2091165"]);
    expect(r.exitCode).toBe(1);
    expect(stderrJSON(r.stderr).code).toBe("BAD_ID");
    expect(s.requests).toHaveLength(0);
  });

  test("a missing id exits 1 with NO_ID", async () => {
    const s = portal();
    const r = await s.run(["detail"]);
    expect(r.exitCode).toBe(1);
    expect(stderrJSON(r.stderr).code).toBe("NO_ID");
  });
});
