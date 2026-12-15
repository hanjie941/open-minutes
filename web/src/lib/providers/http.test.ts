import { describe, expect, it, vi } from "vitest";
import { ProviderError, runPool, withRetry } from "./http";

describe("withRetry", () => {
  it("retries retryable errors with exponential backoff", async () => {
    const delays: number[] = [];
    const fn = vi
      .fn<() => Promise<string>>()
      .mockRejectedValueOnce(new ProviderError("429", 429, true))
      .mockRejectedValueOnce(new ProviderError("503", 503, true))
      .mockResolvedValue("ok");
    await expect(withRetry(fn, { baseDelayMs: 1, onRetry: (_, d) => delays.push(d) })).resolves.toBe("ok");
    expect(delays).toEqual([1, 2]);
  });

  it("fails fast on non-retryable errors and gives up after 3 attempts", async () => {
    const bad = vi.fn<() => Promise<string>>().mockRejectedValue(new ProviderError("400", 400, false));
    await expect(withRetry(bad, { baseDelayMs: 1 })).rejects.toThrow("400");
    expect(bad).toHaveBeenCalledTimes(1);
    const flaky = vi.fn<() => Promise<string>>().mockRejectedValue(new ProviderError("500", 500, true));
    await expect(withRetry(flaky, { baseDelayMs: 1 })).rejects.toThrow("500");
    expect(flaky).toHaveBeenCalledTimes(3);
  });
});

describe("runPool", () => {
  it("caps concurrency and preserves order", async () => {
    let active = 0;
    let peak = 0;
    const tasks = Array.from({ length: 7 }, (_, i) => async () => {
      active++;
      peak = Math.max(peak, active);
      await new Promise((r) => setTimeout(r, 5));
      active--;
      return i;
    });
    await expect(runPool(tasks, 4)).resolves.toEqual([0, 1, 2, 3, 4, 5, 6]);
    expect(peak).toBe(4);
  });
});
