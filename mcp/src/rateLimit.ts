/** Sliding-window rate limit per session key (a token digest over HTTP, one key over stdio). */

export type RateDecision =
  { readonly allowed: true } | { readonly allowed: false; readonly retryAfterS: number };

/** Keys with no hit inside the window are dropped once the map grows past this. */
const SWEEP_AT = 1024;

export class SlidingWindowLimiter {
  readonly limit: number;
  readonly windowMs: number;
  readonly #now: () => number;
  readonly #hits = new Map<string, number[]>();

  constructor(limit: number, windowMs: number, now: () => number = Date.now) {
    if (!Number.isInteger(limit) || limit < 1 || windowMs <= 0) {
      throw new RangeError("limit must be a positive integer and windowMs positive");
    }
    this.limit = limit;
    this.windowMs = windowMs;
    this.#now = now;
  }

  /** Count one hit for `key`, or refuse it and say when the oldest hit leaves the window. */
  take(key: string): RateDecision {
    const now = this.#now();
    const hits = this.#recent(key, now);
    const oldest = hits[0];
    if (oldest !== undefined && hits.length >= this.limit) {
      return {
        allowed: false,
        retryAfterS: Math.max(1, Math.ceil((oldest + this.windowMs - now) / 1000)),
      };
    }
    hits.push(now);
    this.#hits.set(key, hits);
    if (this.#hits.size > SWEEP_AT) this.#sweep(now);
    return { allowed: true };
  }

  #recent(key: string, now: number): number[] {
    return (this.#hits.get(key) ?? []).filter((t) => now - t < this.windowMs);
  }

  #sweep(now: number): void {
    for (const key of [...this.#hits.keys()]) {
      if (this.#recent(key, now).length === 0) this.#hits.delete(key);
    }
  }
}
