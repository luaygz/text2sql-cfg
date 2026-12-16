import { describe, expect, it } from "vitest";

import { SlidingWindowLimiter } from "../../src/rateLimit.ts";

describe("SlidingWindowLimiter", () => {
  it("allows `limit` hits per window per key, then says when to retry", () => {
    let now = 0;
    const limiter = new SlidingWindowLimiter(2, 60_000, () => now);
    expect(limiter.take("a")).toEqual({ allowed: true });
    now = 10_000;
    expect(limiter.take("a")).toEqual({ allowed: true });
    expect(limiter.take("a")).toEqual({ allowed: false, retryAfterS: 50 });
    expect(limiter.take("b")).toEqual({ allowed: true });
    now = 60_000; // the first hit left the window
    expect(limiter.take("a")).toEqual({ allowed: true });
    expect(limiter.take("a")).toEqual({ allowed: false, retryAfterS: 10 });
  });

  it("refuses nonsensical limits", () => {
    expect(() => new SlidingWindowLimiter(0, 1000)).toThrow(RangeError);
    expect(() => new SlidingWindowLimiter(1.5, 1000)).toThrow(RangeError);
    expect(() => new SlidingWindowLimiter(1, 0)).toThrow(RangeError);
  });
});
