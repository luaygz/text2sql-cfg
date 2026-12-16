/**
 * Cuts an answer's result preview to the caps the Python side applies.
 *
 * The API already returns at most `preview_rows` rows of a result that fit the executor's
 * `max_result_bytes`. Cutting again here keeps every MCP response inside the same bounds even
 * if the API sent more, and measures size the way the executor does (`cell_bytes` in
 * src/text2sql/execution/sandbox.py): `cell_overhead_bytes` per column name and per cell, plus
 * the length of each string in characters.
 */
import type { ApiPreview, JsonScalar, PreviewOutput, ResultLimits } from "./schemas.ts";

function characters(text: string): number {
  let count = 0;
  for (const _ of text) count += 1; // code points, as Python's len() counts them
  return count;
}

export function cellBytes(value: JsonScalar, overhead: number): number {
  return typeof value === "string" ? overhead + characters(value) : overhead;
}

export function truncatePreview(preview: ApiPreview, limits: ResultLimits): PreviewOutput {
  const overhead = limits.cell_overhead_bytes;
  const rowCap = Math.min(limits.preview_rows, limits.max_rows);
  let size = preview.columns.reduce((total, name) => total + cellBytes(name, overhead), 0);
  const rows: JsonScalar[][] = [];
  for (const row of preview.rows) {
    if (rows.length >= rowCap) break;
    const rowSize = row.reduce<number>((total, cell) => total + cellBytes(cell, overhead), 0);
    if (size + rowSize > limits.max_result_bytes) break;
    size += rowSize;
    rows.push(row);
  }
  return {
    columns: preview.columns,
    rows,
    row_count: preview.row_count,
    truncated: rows.length < preview.row_count,
  };
}
