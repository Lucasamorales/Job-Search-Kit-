import { afterEach, describe, expect, test } from "bun:test";
import { htmlFetch, jsonFetch } from "../src/helpers";

// The portal contract requires backoff on 429/5xx and a bounded request. A
// stubbed fetch counts attempts; a stubbed setTimeout fires immediately so the
// exhaustion case does not sleep through the real 500ms -> 8s schedule.

const originalFetch = globalThis.fetch;
const originalSetTimeout = globalThis.setTimeout;

afterEach(() => {
  globalThis.fetch = originalFetch;
  globalThis.setTimeout = originalSetTimeout;
});

function instantTimers() {
  globalThis.setTimeout = ((fn: () => void) => originalSetTimeout(fn, 0)) as unknown as typeof setTimeout;
}

function stubFetch(responses: Array<() => Response>): { calls: number; inits: Array<RequestInit | undefined> } {
  const state = { calls: 0, inits: [] as Array<RequestInit | undefined> };
  globalThis.fetch = (async (_url: string | URL | Request, init?: RequestInit) => {
    const i = Math.min(state.calls, responses.length - 1);
    state.calls++;
    state.inits.push(init);
    return responses[i]();
  }) as unknown as typeof fetch;
  return state;
}

describe("fetch retry/backoff", () => {
  test("retries a 429 and succeeds on the next attempt", async () => {
    instantTimers();
    const state = stubFetch([
      () => new Response("", { status: 429 }),
      () => new Response('{"data":[]}', { status: 200 }),
    ]);
    expect(await jsonFetch("https://www.getonbrd.com/api/v0/search/jobs?query=x")).toEqual({ data: [] });
    expect(state.calls).toBe(2);
  });

  test("returns null/empty on 404 without retrying", async () => {
    const state = stubFetch([() => new Response("", { status: 404 })]);
    expect(await jsonFetch("https://www.getonbrd.com/x")).toBeNull();
    expect(await htmlFetch("https://www.getonbrd.com/x")).toBe("");
    expect(state.calls).toBe(2);
  });

  test("gives up after the initial attempt plus six retries on persistent 5xx", async () => {
    instantTimers();
    const state = stubFetch([() => new Response("", { status: 503 })]);
    await expect(htmlFetch("https://www.getonbrd.com/x")).rejects.toThrow(/503/);
    expect(state.calls).toBe(7);
  });

  test("sends the honest tool User-Agent and a timeout signal", async () => {
    const state = stubFetch([() => new Response("<html></html>", { status: 200 })]);
    await htmlFetch("https://www.getonbrd.com/x");
    const headers = state.inits[0]?.headers as Record<string, string>;
    expect(headers["User-Agent"]).toBe("Mozilla/5.0 (compatible; getonbrd-cli/1.0)");
    expect(state.inits[0]?.signal).toBeInstanceOf(AbortSignal);
  });
});
