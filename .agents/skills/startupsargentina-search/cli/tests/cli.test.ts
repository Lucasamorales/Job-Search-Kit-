import { describe, expect, test } from "bun:test";
import { join } from "node:path";
import { parseJSON, runCLI, runCLIWithRoutes } from "./helpers";

const fixture = (name: string) => Bun.file(join(import.meta.dir, "fixtures", name)).text();
const BASE = "https://www.startupsargentina.com";
const UUID = "f0d5a302-5b45-494d-b96b-f3bc6c9acfc6";

interface SearchOut {
  meta: Record<string, unknown>;
  results: Array<Record<string, unknown>>;
}

describe("search (fixture-served)", () => {
  test("keyword search reads /jobs?q= and emits the contract JSON", async () => {
    const url = `${BASE}/jobs?q=full+stack`;
    const res = await runCLIWithRoutes(["search", "-q", "full stack"], [{ url, body: await fixture("keyword-full-stack.html") }]);
    const out = parseJSON<SearchOut>(res);
    expect(res.hits).toEqual([url]);
    expect(out.meta).toMatchObject({ count: 3, page: 1, total: 45, truncated: true });
    expect(out.results[0]).toMatchObject({
      id: "1035ed56-0ab7-4202-b8f0-0ee55db409c9",
      title: "Mobile Engineer (Argentina, All Levels)",
      company: "Sezzle",
      location: "Argentina",
      url: `${BASE}/empleos/sezzle/1035ed56-0ab7-4202-b8f0-0ee55db409c9/mobile-engineer-argentina-all-levels`,
    });
    for (const r of out.results) for (const k of ["id", "title", "company", "location", "date", "url"]) expect(k in r).toBe(true);
  });

  test("browse listing maps --area/--remote/--page onto /empleos", async () => {
    const url = `${BASE}/empleos?area=engineering&modo=remoto&page=2`;
    const res = await runCLIWithRoutes(
      ["search", "--area", "engineering", "--remote", "remote", "--page", "2", "--format", "table"],
      [{ url, body: await fixture("listing-engineering-remoto-p2.html") }],
    );
    expect(res.exitCode).toBe(0);
    expect(res.hits).toEqual([url]);
    expect(res.stdout).toContain("Software Engineer Ssr");
    expect(res.stdout).toContain("44d1be0a-05e1-4aea-934e-dd0b7d4c2d24");
  });

  test("a listing page other than the one asked for yields no rows", async () => {
    const url = `${BASE}/empleos?area=engineering&modo=remoto&page=5`;
    const res = await runCLIWithRoutes(["search", "--area", "engineering", "--remote", "remoto", "--page", "5"], [
      { url, body: await fixture("listing-engineering-remoto-p2.html") },
    ]);
    const out = parseJSON<SearchOut>(res);
    expect(out.results).toEqual([]);
  });

  test("keyword search past page 1 is empty and makes no request", async () => {
    const res = await runCLIWithRoutes(["search", "-q", "python", "--page", "2"], []);
    const out = parseJSON<SearchOut>(res);
    expect(res.hits).toEqual([]);
    expect(out.results).toEqual([]);
    expect(out.meta.page).toBe(2);
  });
});

describe("detail (fixture-served)", () => {
  test("a UUID is fetched through the redirecting placeholder path", async () => {
    const url = `${BASE}/empleos/x/${UUID}/x`;
    const res = await runCLIWithRoutes(["detail", UUID], [{ url, body: await fixture("detail-sezzle-data-engineer.html") }]);
    const job = parseJSON<Record<string, unknown>>(res);
    expect(res.hits).toEqual([url]);
    expect(job).toMatchObject({ id: UUID, title: "Data Engineer II, Credit Reporting", company: "Sezzle", date: "2026-11-06" });
  });

  test("a posting URL is fetched at its canonical path; plain output is readable", async () => {
    const url = `${BASE}/empleos/sezzle/${UUID}/data-engineer-ii-credit-reporting`;
    const res = await runCLIWithRoutes(["detail", `${url}?from=jobs&q=python`, "--format", "plain"], [
      { url, body: await fixture("detail-sezzle-data-engineer.html") },
    ]);
    expect(res.exitCode).toBe(0);
    const lines = res.stdout.split("\n");
    expect(lines[0]).toBe("Data Engineer II, Credit Reporting");
    expect(lines[1]).toBe("Sezzle · Argentina");
    expect(res.stdout).toContain("About Sezzle:");
    expect(res.stdout).toContain("Apply (employer site): https://job-boards.greenhouse.io/sezzle/jobs/8061192003");
    expect(res.stdout).not.toContain("utm_");
  });

  test("a 404 is NOT_FOUND on stderr", async () => {
    const res = await runCLIWithRoutes(["detail", UUID], [{ url: `${BASE}/empleos/x/${UUID}/x`, body: "", status: 404 }]);
    expect(res.exitCode).toBe(1);
    expect(res.stdout).toBe("");
    expect(JSON.parse(res.stderr).code).toBe("NOT_FOUND");
  });
});

describe("argument validation (no requests)", () => {
  const cases: Array<[string, string[], string]> = [
    ["bogus flag", ["search", "-q", "python", "--location", "Cordoba"], "UNKNOWN_FLAG"],
    ["empty query", ["search", "-q", ""], "BAD_ARG"],
    ["stray positional", ["search", "python"], "BAD_ARG"],
    ["query + area", ["search", "-q", "python", "--area", "engineering"], "CONFLICTING_FILTERS"],
    ["query + remote", ["search", "-q", "python", "--remote", "remoto"], "CONFLICTING_FILTERS"],
    ["unknown area", ["search", "--area", "devops"], "BAD_ARG"],
    ["bare --remote", ["search", "--remote"], "BAD_ARG"],
    ["bad format", ["search", "-q", "python", "--format", "csv"], "BAD_ARG"],
    ["fractional limit", ["search", "-q", "python", "--limit", "2.5"], "BAD_ARG"],
    ["detail without id", ["detail"], "NO_ID"],
    ["detail foreign host", ["detail", "https://job-boards.greenhouse.io/sezzle/jobs/8061192003"], "BAD_ID"],
    ["detail bad format", ["detail", UUID, "--format", "table"], "BAD_ARG"],
    ["unknown command", ["apply", UUID], "BAD_CMD"],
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
