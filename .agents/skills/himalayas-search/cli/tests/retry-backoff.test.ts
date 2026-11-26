import { afterEach, describe, expect, test } from "bun:test";
import { jsonFetch } from "../src/helpers";

// The portal contract requires backoff on 429/5xx. A stubbed fetch counts
// attempts, and a stubbed setTimeout fires immediately so the exhaustion case
// does not sleep through the real 500ms -> 8s schedule.

const originalFetch = globalThis.fetch;
const originalSetTimeout = globalThis.setTimeout;

afterEach(() => {
  globalThis.fetch = originalFetch;
  globalThis.setTimeout = originalSetTimeout;
});

function instantTimers() {
  globalThis.setTimeout = ((fn: () => void) => originalSetTimeout(fn, 0)) as unknown as typeof setTimeout;
}

function stubFetch(responses: Array<() => Response>): { calls: number } {
  const state = { calls: 0 };
  globalThis.fetch = (async () => {
    const i = Math.min(state.calls, responses.length - 1);
    state.calls++;
    return responses[i]();
  }) as unknown as typeof fetch;
  return state;
}

describe("jsonFetch retry/backoff", () => {
  test("retries a 429 and succeeds on the next attempt", async () => {
    instantTimers();
    const state = stubFetch([
      () => new Response("", { status: 429 }),
      () => new Response('{"jobs":[]}', { status: 200 }),
    ]);
    expect(await jsonFetch("https://himalayas.app/jobs/api/search")).toEqual({ jobs: [] });
    expect(state.calls).toBe(2);
  });

  test("returns null on 404 without retrying", async () => {
    const state = stubFetch([() => new Response('{"ok":false}', { status: 404 })]);
    expect(await jsonFetch("https://himalayas.app/x")).toBeNull();
    expect(state.calls).toBe(1);
  });

  test("does not retry a 400; surfaces the API's errors text", async () => {
    const state = stubFetch([() => new Response('{"ok":false,"errors":"Invalid country"}', { status: 400 })]);
    await expect(jsonFetch("https://himalayas.app/x")).rejects.toThrow(/Invalid country/);
    expect(state.calls).toBe(1);
  });

  test("gives up after the initial attempt plus six retries on persistent 5xx", async () => {
    instantTimers();
    const state = stubFetch([() => new Response("", { status: 503 })]);
    await expect(jsonFetch("https://himalayas.app/x")).rejects.toThrow(/503/);
    expect(state.calls).toBe(7);
  });
});
