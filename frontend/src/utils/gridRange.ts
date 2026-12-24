// 插入分段點 for the generic tables whose rows are about a range of sizes
// (R角大小、直棒型體、盤線型體、退火客製): one row becomes two. The same idea as on
// 公差清單 (utils/toleranceSplit.ts), but started from the row to be cut.
//
// A row covers low < size <= high, so the point itself stays with the lower
// half: the row that is already there. The new one takes the upper half with
// all other values copied, and until it is edited every size keeps its default.

import type { GridFieldSchema, GridRange, GridRowData } from "@/types/api";

import { cellText, type GridRow, newRow } from "./gridRows";
import { formatSize, suggestCode } from "./toleranceSplit";

const CODE = "code";

function boundsOf(range: GridRange, row: GridRow): { low: number; high: number } | null {
  const [low, high] = [cellText(row.values[range.low]), cellText(row.values[range.high])];
  if (low === "" || high === "" || !(Number(low) < Number(high))) return null;
  return { low: Number(low), high: Number(high) };
}

/** Not for a single size (退火客製 leaves the lower bound blank), nor while the range isn't filled in. */
export const canCut = (range: GridRange | null, row: GridRow): boolean =>
  range !== null && boundsOf(range, row) !== null;

/** 「10–18」 */
export function rangeText(range: GridRange, row: GridRow): string {
  const bounds = boundsOf(range, row);
  return bounds ? `${formatSize(bounds.low)}–${formatSize(bounds.high)}` : "";
}

/** Why the row can't be cut there; "" when it can. */
export function cutProblem(fields: GridFieldSchema[], range: GridRange, row: GridRow, typed: string): string {
  const text = typed.normalize("NFKC").trim();
  const bounds = boundsOf(range, row);
  if (!/^(\d+\.?\d*|\.\d+)$/.test(text)) return "請輸入數字";
  const at = Number(text);
  if (!bounds || at <= bounds.low || at >= bounds.high) return `請輸入 ${rangeText(range, row)} 之間的數值，不含兩端`;
  const decimals = fields.find((f) => f.column_name === range.high)?.decimals ?? 2;
  if ((text.split(".")[1] ?? "").replace(/0+$/, "").length > decimals) return `最多 ${decimals} 位小數`;
  return "";
}

/** Cuts the row at `typed` (see cutProblem) and puts the new one right behind it. */
export function cutRow(
  fields: GridFieldSchema[],
  range: GridRange,
  rows: GridRow[],
  row: GridRow,
  typed: string,
): GridRow {
  const at = String(Number(typed.normalize("NFKC")));
  const values: GridRowData = Object.fromEntries(
    fields.filter((f) => f.edit_mode !== "N").map((f) => [f.column_name, row.values[f.column_name]]),
  );
  values[range.low] = at;
  if (CODE in values) {
    const codes = rows.map((r) => ({
      code: cellText(r.values[CODE]),
      shape: cellText(r.values.shape),
      shape_param: "",
      size_gt: null,
      size_le: null,
    }));
    values[CODE] = suggestCode(codes, cellText(row.values.shape), "");
  }
  const created = newRow(fields, values);
  created.cutFrom = row.uid;
  row.values[range.high] = at;
  rows.splice(rows.findIndex((r) => r.uid === row.uid) + 1, 0, created);
  return created;
}

/** Taking the new row away again gives its sizes back to the row they came
 * from, unless the two have been moved apart since. */
export function giveBack(range: GridRange, rows: GridRow[], removed: GridRow): void {
  const from = rows.find((r) => r.uid === removed.cutFrom);
  if (!from) return;
  const [end, start] = [cellText(from.values[range.high]), cellText(removed.values[range.low])];
  if (end === "" || start === "" || Number(end) !== Number(start)) return;
  from.values[range.high] = removed.values[range.high];
  for (const r of rows) if (r.cutFrom === removed.uid) r.cutFrom = from.uid;
}
