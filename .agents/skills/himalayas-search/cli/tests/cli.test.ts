import { describe, expect, test } from "bun:test";
import { join } from "node:path";
import { FIXTURES, json, parseJSON, parsedStderr, runCLI, runWithServer } from "./helpers";

const searchBody = await Bun.file(join(FIXTURES, "search-response.json")).json();
const detailBody = await Bun.file(join(FIXTURES, "detail-response.json")).json();

describe("search (offline, local server)", () => {
  test("returns the fixture's jobs in the contract shape", async () => {
    const { result, requests } = await runWithServer(["search", "-q", "full stack", "--country", "AR"], () => json(searchBody));
    const out = parseJSON<{ meta: { count: number; page: number; total: number }; results: Array<Record<string, unknown>> }>(result);
    expect(result.stderr).toBe("");
    expect(out.meta).toEqual({ count: 3, page: 1, total: 308 });
    expect(out.results[0]).toMatchObject({
      id: "micro1/aerodynamics-expert-msc-or-phd",
      title: "Aerodynamics Expert (MSc. or PhD)",
      company: "micro1",
      location: "Anywhere",
      url: "https://himalayas.app/companies/micro1/jobs/aerodynamics-expert-msc-or-phd",
    });
    expect(requests).toHaveLength(1);
    expect(requests[0].pathname).toBe("/jobs/api/search");
    expect(requests[0].searchParams.get("q")).toBe("full stack");
    expect(requests[0].searchParams.get("country")).toBe("AR");
  });

  test("--limit caps results client-side and --page is sent to the API", async () => {
    const { result, requests } = await runWithServer(["search", "-q", "python", "--page", "3", "-n", "1"], () => json(searchBody));
    const out = parseJSON<{ meta: { count: number; page: number }; results: unknown[] }>(result);
    expect(out.results).toHaveLength(1);
    expect(out.meta.page).toBe(3);
    expect(requests[0].searchParams.get("page")).toBe("3");
  });

  test("--jobage asks for newest-first", async () => {
    const { result, requests } = await runWithServer(["search", "-q", "python", "--jobage", "7"], () => json(searchBody));
    expect(result.exitCode).toBe(0);
    expect(requests[0].searchParams.get("sort")).toBe("recent");
  });

  test("table and plain formats render", async () => {
    const table = (await runWithServer(["search", "--format", "table"], () => json(searchBody))).result;
    expect(table.exitCode).toBe(0);
    expect(table.stdout).toContain("micro1/aerodynamics-expert-msc-or-phd");
    const plain = (await runWithServer(["search", "--format", "plain"], () => json(searchBody))).result;
    expect(plain.stdout).toContain("id: micro1/aerodynamics-expert-msc-or-phd");
  });

  test("an API 400 surfaces the API's message on stderr and exits 1", async () => {
    const { result } = await runWithServer(["search", "--country", "LATAM"], () => json({ ok: false, errors: "Invalid country" }, 400));
    expect(result.exitCode).toBe(1);
    expect(result.stdout).toBe("");
    expect(parsedStderr(result.stderr)).toEqual({ error: "Himalayas API: Invalid country", code: "BAD_ARG" });
  });
});

describe("detail (offline, local server)", () => {
  test("fetches the per-job endpoint and prints readable text", async () => {
    const { result, requests } = await runWithServer(
      ["detail", "https://himalayas.app/companies/lemon-io/jobs/senior-react-native-developer-5321943776", "--format", "plain"],
      () => json(detailBody),
    );
    expect(result.exitCode).toBe(0);
    expect(requests[0].pathname).toBe("/jobs/api/companies/lemon-io/jobs/senior-react-native-developer-5321943776");
    expect(result.stdout.split("\n")[0]).toBe("Senior React Native Developer");
    expect(result.stdout).not.toMatch(/<\/?(p|li|ul|strong)>/);
    expect(result.stdout).toContain("Status: ACTIVE");
  });

  test("404 exits 1 with NOT_FOUND", async () => {
    const { result } = await runWithServer(["detail", "a/b"], () => json({ ok: false, errors: "Job not found." }, 404));
    expect(result.exitCode).toBe(1);
    expect(parsedStderr(result.stderr).code).toBe("NOT_FOUND");
  });

  test("410 exits 1 with JOB_CLOSED and the closing date", async () => {
    const { result } = await runWithServer(["detail", "a/b"], () =>
      json({ ok: false, errors: "Job expired", expired: true, expiryDate: 1794000000 }, 410),
    );
    expect(result.exitCode).toBe(1);
    const err = parsedStderr(result.stderr);
    expect(err.code).toBe("JOB_CLOSED");
    expect(err.error).toContain("2026-");
  });
});

describe("argument validation (no network)", () => {
  const cases: Array<[string[], string]> = [
    [["search", "--bogus", "x"], "UNKNOWN_FLAG"],
    [["search", "-x", "x"], "UNKNOWN_FLAG"],
    [["search", "--location", "Argentina"], "UNKNOWN_FLAG"],
    [["search", "-q"], "BAD_ARG"],
    [["search", "-q", ""], "BAD_ARG"],
    [["search", "--country", "--limit", "3"], "BAD_ARG"],
    [["search", "--format", "xml"], "BAD_ARG"],
    [["search", "--sort", "newest"], "BAD_ARG"],
    [["search", "--page", "1.5"], "BAD_ARG"],
    [["search", "--limit", "0"], "BAD_ARG"],
    [["search", "--jobage", "7days"], "BAD_ARG"],
    [["search", "python"], "BAD_ARG"],
    [["detail"], "NO_ID"],
    [["detail", "a/b", "--format", "table"], "BAD_ARG"],
    [["detail", "https://evil.com/companies/a/jobs/b"], "BAD_ID"],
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
