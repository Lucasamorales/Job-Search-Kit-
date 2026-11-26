import { afterEach, describe, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { startFixtureServer, type FixtureServer } from "./helpers";

// End-to-end through the real CLI with a fetch preload: remoteok.com requests go
// to a local server serving the captured fixtures, anything else throws. No test
// here can reach the live portal.

const FEED = readFileSync(join(import.meta.dir, "fixtures/feed-python.json"), "utf8");
const PAGE = readFileSync(join(import.meta.dir, "fixtures/job-page.html"), "utf8");
const LEGAL_ONLY = JSON.stringify([JSON.parse(FEED)[0]]);

let server: FixtureServer | null = null;
afterEach(() => {
  server?.stop();
  server = null;
});

/** The python tag feed and the latest feed both serve the fixture; any other tag is empty. */
function portal(latest = FEED): FixtureServer {
  server = startFixtureServer((url) => {
    const json = { headers: { "content-type": "application/json" } };
    if (url.pathname === "/api") {
      const tag = url.searchParams.get("tag");
      if (tag === null) return new Response(latest, json);
      return new Response(tag === "python" ? FEED : LEGAL_ONLY, json);
    }
    if (url.pathname === "/remote-jobs/1137572") return new Response(PAGE, { headers: { "content-type": "text/html" } });
    return new Response("not found", { status: 404 });
  });
  return server;
}

const route = (u: URL) => u.pathname + u.search;
const stderrJSON = (s: string): { error: string; code: string } => JSON.parse(s);

describe("search", () => {
  test("a query that is a tag reads the tag feed and returns the contract shape", async () => {
    const s = portal();
    const r = await s.run(["search", "-q", "python", "--format", "json"]);
    expect(r.exitCode).toBe(0);
    expect(r.stderr).toBe("");
    const out = JSON.parse(r.stdout);
    expect(out.meta).toMatchObject({ page: 1, total: 4, source: "Remote OK", tag: "python", feed: "tag", cached: false });
    expect(out.meta.count).toBe(out.results.length);
    expect(out.results.find((j: { id: string }) => j.id === "1137572")).toMatchObject({
      title: "Senior Software Engineer LATAM",
      company: "Wagmo",
      location: null,
      date: "2026-10-26",
      url: "https://remoteok.com/remote-jobs/remote-senior-software-engineer-latam-wagmo-1137572",
    });
    expect(s.requests.map(route)).toEqual(["/api?tag=python"]);
  });

  test("a query with no tag feed falls back to the latest feed and filters client-side", async () => {
    const s = portal();
    const r = await s.run(["search", "-q", "latam engineer"]);
    expect(r.exitCode).toBe(0);
    const out = JSON.parse(r.stdout);
    expect(out.meta).toMatchObject({ tag: "latam-engineer", feed: "latest-after-empty-tag" });
    expect(out.results.map((j: { id: string }) => j.id)).toEqual(["1137572"]);
    expect(s.requests.map(route)).toEqual(["/api?tag=latam-engineer", "/api"]);
  });

  test("--tag reads exactly that feed, with no fallback", async () => {
    const s = portal();
    const r = await s.run(["search", "--tag", "golang"]);
    expect(r.exitCode).toBe(0);
    expect(JSON.parse(r.stdout).results).toEqual([]);
    expect(s.requests.map(route)).toEqual(["/api?tag=golang"]);
  });

  test("a repeated search within the TTL is served from the cache", async () => {
    const s = portal();
    await s.run(["search", "-q", "python"]);
    const r = await s.run(["search", "-q", "python", "--region", "latam"]);
    expect(JSON.parse(r.stdout).meta.cached).toBe(true);
    expect(s.requests).toHaveLength(1);
  });

  test("table output names Remote OK as the source", async () => {
    const r = await portal().run(["search", "-q", "python", "--format", "table"]);
    expect(r.exitCode).toBe(0);
    expect(r.stdout).toContain("Senior Software Engineer LATAM");
    expect(r.stdout).toContain("Source: Remote OK");
  });

  test("an unknown flag exits 1 with a JSON error on stderr", async () => {
    const s = portal();
    const r = await s.run(["search", "--location", "Argentina"]);
    expect(r.exitCode).toBe(1);
    expect(r.stdout).toBe("");
    expect(stderrJSON(r.stderr).code).toBe("UNKNOWN_FLAG");
    expect(s.requests).toHaveLength(0);
  });

  test.each([
    [["search", "-q"]],
    [["search", "--tag", "python,react"]],
    [["search", "--region", ","]],
    [["search", "--jobage", "0"]],
    [["search", "--format", "xml"]],
  ])("bad value %p exits 1 with BAD_ARG", async (args) => {
    const s = portal();
    const r = await s.run(args);
    expect(r.exitCode).toBe(1);
    expect(stderrJSON(r.stderr).code).toBe("BAD_ARG");
    expect(s.requests).toHaveLength(0);
  });
});

describe("detail", () => {
  test("a job from the cached search feed is answered with no further request", async () => {
    const s = portal();
    await s.run(["search", "-q", "python"]);
    const r = await s.run(["detail", "1137572", "--format", "plain"]);
    expect(r.exitCode).toBe(0);
    expect(r.stdout).toContain("Senior Software Engineer LATAM");
    expect(r.stdout).toContain("Remote role based in Latin America.");
    expect(r.stdout).toContain("Source: Remote OK");
    expect(s.requests).toHaveLength(1);
  });

  test("with no cache, the latest feed is read first", async () => {
    const s = portal();
    const r = await s.run(["detail", "https://remoteOK.com/remote-jobs/remote-senior-software-engineer-latam-wagmo-1137572"]);
    expect(r.exitCode).toBe(0);
    expect(JSON.parse(r.stdout)).toMatchObject({ id: "1137572", via: "feed" });
    expect(s.requests.map(route)).toEqual(["/api"]);
  });

  test("an id in no feed falls back to the job page's JSON-LD", async () => {
    const s = portal(LEGAL_ONLY);
    const r = await s.run(["detail", "1137572"]);
    expect(r.exitCode).toBe(0);
    expect(JSON.parse(r.stdout)).toMatchObject({ id: "1137572", title: "Senior Software Engineer LATAM", via: "page" });
    expect(s.requests.map(route)).toEqual(["/api", "/remote-jobs/1137572"]);
  });

  test("an unknown id is NOT_FOUND", async () => {
    const r = await portal().run(["detail", "999999"]);
    expect(r.exitCode).toBe(1);
    expect(stderrJSON(r.stderr).code).toBe("NOT_FOUND");
  });

  test("a URL on another host is rejected before any request", async () => {
    const s = portal();
    const r = await s.run(["detail", "https://jobs.lever.co/acme/1137572"]);
    expect(r.exitCode).toBe(1);
    expect(stderrJSON(r.stderr).code).toBe("BAD_ID");
    expect(s.requests).toHaveLength(0);
  });

  test("a missing id exits 1 with NO_ID", async () => {
    const r = await portal().run(["detail"]);
    expect(r.exitCode).toBe(1);
    expect(stderrJSON(r.stderr).code).toBe("NO_ID");
  });
});
