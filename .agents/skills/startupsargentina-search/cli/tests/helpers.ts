import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "path";

const CLI_PATH = join(import.meta.dir, "../src/cli.ts");

export interface CLIResult {
  stdout: string;
  stderr: string;
  exitCode: number;
}

// runCLI / parseJSON: copied from jobindex-search/cli/tests/helpers.ts.
export async function runCLI(args: string[]): Promise<CLIResult> {
  const proc = Bun.spawn(["bun", "run", CLI_PATH, ...args], {
    stdout: "pipe",
    stderr: "pipe",
  });

  const [stdout, stderr, exitCode] = await Promise.all([
    new Response(proc.stdout).text(),
    new Response(proc.stderr).text(),
    proc.exited,
  ]);

  return { stdout: stdout.trim(), stderr: stderr.trim(), exitCode };
}

export function parseJSON<T = unknown>(result: CLIResult): T {
  if (result.exitCode !== 0) {
    throw new Error(
      `CLI exited with code ${result.exitCode}. stderr: ${result.stderr}`
    );
  }
  try {
    return JSON.parse(result.stdout) as T;
  } catch {
    throw new Error(
      `Failed to parse JSON. stdout: ${result.stdout}\nstderr: ${result.stderr}`
    );
  }
}

export interface Route {
  /** Exact request URL the CLI must send. */
  url: string;
  body: string;
  status?: number;
  contentType?: string;
}

/**
 * Run the documented CLI in a fresh process with every portal request served
 * from fixtures (the local-server + fetch-preload pattern of the shipped
 * portal tests). A request for any URL not listed fails the run, so the test
 * also pins exactly which requests the CLI makes - and none reaches the network.
 */
export async function runCLIWithRoutes(
  args: string[],
  routes: Route[],
): Promise<CLIResult & { hits: string[] }> {
  const hits: string[] = [];
  const server = Bun.serve({
    hostname: "127.0.0.1",
    port: 0,
    fetch(req) {
      const i = Number(new URL(req.url).pathname.split("/").pop());
      const r = routes[i];
      if (!r) return new Response("no route", { status: 500 });
      hits.push(r.url);
      return new Response(r.body, {
        status: r.status ?? 200,
        headers: { "Content-Type": r.contentType ?? "text/html; charset=utf-8" },
      });
    },
  });
  const dir = mkdtempSync(join(tmpdir(), "portal-cli-test-"));
  const preload = join(dir, "fetch.ts");
  writeFileSync(
    preload,
    `
    const urls = ${JSON.stringify(routes.map((r) => r.url))};
    const originalFetch = globalThis.fetch;
    globalThis.fetch = (input, init) => {
      const url = input instanceof Request ? input.url : String(input);
      const i = urls.indexOf(url);
      if (i === -1) throw new Error("Unexpected fixture request: " + url);
      return originalFetch(${JSON.stringify(server.url.origin)} + "/route/" + i, init);
    };
  `,
  );
  try {
    const proc = Bun.spawn([process.execPath, "run", "--preload", preload, CLI_PATH, ...args], {
      stdout: "pipe",
      stderr: "pipe",
    });
    const [stdout, stderr, exitCode] = await Promise.all([
      new Response(proc.stdout).text(),
      new Response(proc.stderr).text(),
      proc.exited,
    ]);
    return { stdout: stdout.trim(), stderr: stderr.trim(), exitCode, hits };
  } finally {
    server.stop(true);
    rmSync(dir, { recursive: true, force: true });
  }
}
