import { afterEach, describe, expect, test } from "bun:test";
import { httpFetch } from "../src/helpers";

// The portal contract requires backoff on 429/5xx, "" on 404 and a request
// timeout. A stubbed fetch counts attempts, and a stubbed setTimeout fires
// immediately so the exhaustion case does not sleep through the real schedule.

const originalFetch = globalThis.fetch;
const originalSetTimeout = globalThis.setTimeout;

afterEach(() => {
  globalThis.fetch = originalFetch;
  globalThis.setTimeout = originalSetTimeout;
});

function instantTimers() {
  globalThis.setTimeout = ((fn: () => void) => originalSetTimeout(fn, 0)) as unknown as typeof setTimeout;
}

function stubFetch(responses: Array<() => Response>): { calls: number; init?: RequestInit } {
  const state: { calls: number; init?: RequestInit } = { calls: 0 };
  globalThis.fetch = (async (_url: string | URL | Request, init?: RequestInit) => {
    const i = Math.min(state.calls, responses.length - 1);
    state.calls++;
    state.init = init;
    return responses[i]();
  }) as unknown as typeof fetch;
  return state;
}

describe("httpFetch", () => {
  test("retries a 429 and succeeds on the next attempt", async () => {
    instantTimers();
    const state = stubFetch([() => new Response("", { status: 429 }), () => new Response('{"jobs":[]}')]);
    expect(await httpFetch("https://remotive.com/api/remote-jobs")).toBe('{"jobs":[]}');
    expect(state.calls).toBe(2);
  });

  test("returns an empty string on 404 without retrying", async () => {
    const state = stubFetch([() => new Response("", { status: 404 })]);
    expect(await httpFetch("https://remotive.com/x")).toBe("");
    expect(state.calls).toBe(1);
  });

  test("gives up after the initial attempt plus six retries on persistent 5xx", async () => {
    instantTimers();
    const state = stubFetch([() => new Response("", { status: 503 })]);
    await expect(httpFetch("https://remotive.com/x")).rejects.toThrow(/503/);
    expect(state.calls).toBe(7);
  });

  test("sends the honest CLI user agent and an AbortSignal timeout", async () => {
    const state = stubFetch([() => new Response("ok")]);
    await httpFetch("https://remotive.com/x");
    expect(state.init?.signal).toBeInstanceOf(AbortSignal);
    expect((state.init?.headers as Record<string, string>)["User-Agent"]).toBe("Mozilla/5.0 (compatible; remotive-cli/1.0)");
  });
});
