import { join } from "path";

const CLI_PATH = join(import.meta.dir, "../src/cli.ts");

export interface CLIResult {
  stdout: string;
  stderr: string;
  exitCode: number;
}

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

// --- Added for the network-free CLI tests -----------------------------------
// Run the CLI with a fetch preload that routes every remoteok.com request to a
// local fixture server and throws on any other origin, plus an isolated feed
// cache directory, so no test can reach the live portal.

import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";

export interface FixtureServer {
  requests: URL[];
  cacheDir: string;
  run(args: string[], env?: Record<string, string>): Promise<CLIResult>;
  stop(): void;
}

export function startFixtureServer(route: (url: URL) => Response | Promise<Response>): FixtureServer {
  const requests: URL[] = [];
  const server = Bun.serve({
    hostname: "127.0.0.1",
    port: 0,
    fetch(request) {
      const url = new URL(request.url);
      requests.push(url);
      return route(url);
    },
  });
  const dir = mkdtempSync(join(tmpdir(), "remoteok-cli-test-"));
  const cacheDir = join(dir, "cache");
  const preload = join(dir, "fetch.ts");
  writeFileSync(preload, `
    const originalFetch = globalThis.fetch;
    globalThis.fetch = (input, init) => {
      const url = new URL(input instanceof Request ? input.url : String(input));
      if (url.origin !== "https://remoteok.com") {
        throw new Error("Unexpected external request: " + url.origin);
      }
      return originalFetch(${JSON.stringify(server.url.origin)} + url.pathname + url.search, init);
    };
  `);
  return {
    requests,
    cacheDir,
    async run(args, env = {}) {
      const proc = Bun.spawn([process.execPath, "run", "--preload", preload, CLI_PATH, ...args], {
        stdout: "pipe",
        stderr: "pipe",
        env: { ...process.env, REMOTEOK_CACHE_DIR: cacheDir, ...env },
      });
      const [stdout, stderr, exitCode] = await Promise.all([
        new Response(proc.stdout).text(),
        new Response(proc.stderr).text(),
        proc.exited,
      ]);
      return { stdout: stdout.trim(), stderr: stderr.trim(), exitCode };
    },
    stop() {
      server.stop(true);
      rmSync(dir, { recursive: true, force: true });
    },
  };
}
