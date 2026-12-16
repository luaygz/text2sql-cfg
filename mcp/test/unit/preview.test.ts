import { describe, expect, it } from "vitest";

import { cellBytes, truncatePreview } from "../../src/preview.ts";
import type { ResultLimits } from "../../src/schemas.ts";

const LIMITS: ResultLimits = {
  preview_rows: 10,
  max_rows: 200,
  max_result_bytes: 10_000_000,
  cell_overhead_bytes: 8,
};

describe("cellBytes", () => {
  it("counts like the executor: overhead plus characters for strings, overhead otherwise", () => {
    expect(cellBytes("abc", 8)).toBe(11);
    expect(cellBytes(42, 8)).toBe(8);
    expect(cellBytes(null, 8)).toBe(8);
    // One code point outside the BMP is one character in Python, two UTF-16 units in JS.
    expect(cellBytes("😀", 8)).toBe(9);
  });
});

describe("truncatePreview", () => {
  const rows = Array.from({ length: 30 }, (_, i) => [i, `row ${i}`]);

  it("keeps at most preview_rows rows and reports truncation against row_count", () => {
    const out = truncatePreview({ columns: ["id", "name"], rows, row_count: 30 }, LIMITS);
    expect(out.rows).toHaveLength(10);
    expect(out).toMatchObject({ row_count: 30, truncated: true });
  });

  it("never exceeds the executor row cap even if preview_rows is larger", () => {
    const out = truncatePreview(
      { columns: ["id", "name"], rows, row_count: 30 },
      { ...LIMITS, preview_rows: 50, max_rows: 5 },
    );
    expect(out.rows).toHaveLength(5);
  });

  it("stops before the row that would pass max_result_bytes", () => {
    // Columns: 2 x (8 + 2) = 20 bytes. Each row: 8 + (8 + 1) = 17 bytes.
    const small = {
      columns: ["id", "nm"],
      rows: [
        [1, "a"],
        [2, "b"],
        [3, "c"],
      ],
      row_count: 3,
    };
    expect(truncatePreview(small, { ...LIMITS, max_result_bytes: 54 }).rows).toHaveLength(2);
    expect(truncatePreview(small, { ...LIMITS, max_result_bytes: 71 }).rows).toHaveLength(3);
  });

  it("passes a preview within every cap through unchanged", () => {
    const preview = {
      columns: ["subject"],
      rows: [["Dashboard shows wrong totals"]],
      row_count: 1,
    };
    expect(truncatePreview(preview, LIMITS)).toEqual({ ...preview, truncated: false });
  });
});
