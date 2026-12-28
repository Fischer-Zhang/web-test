// The arithmetic on size ranges behind the 公差清單 page: cutting a segment
// (插入分段點), joining two (合併) and what a deletion leaves without any
// tolerance. No Vue, no Element Plus -- plain data in, plain data out -- so
// the rules can be unit tested without a DOM (see
// __tests__/toleranceSplit.test.ts).
//
// A tolerance segment covers the range (size_gt, size_le]: a size belongs to
// it when size_gt < size <= size_le. "Inserting a split point" cuts the one
// segment that strictly contains the point into two at that point; the point
// itself belongs to the lower half. Nothing else moves. Merging is the
// reverse. See db/business-rules.md §13.

export interface SplitRow {
  code: string;
  shape: string;
  shape_param: string;
  size_gt: number | null;
  size_le: number | null;
}

export interface SplitGroup {
  shape: string;
  shape_param: string;
}

export interface SizeRange {
  size_gt: number;
  size_le: number;
}

export type SplitFailureReason =
  | "no-number"
  | "too-many-decimals"
  | "no-group"
  | "overlap"
  | "at-boundary"
  | "out-of-range"
  | "in-gap";

export interface SplitFailure {
  ok: false;
  reason: SplitFailureReason;
  message: string;
}

export interface SplitPlan {
  ok: true;
  /** Position, in the array given to planSplit, of the segment being cut. */
  index: number;
  /** That segment's code. */
  code: string;
  at: number;
  original: SizeRange;
  /** What the cut segment keeps. */
  lower: SizeRange;
  /** What the new segment takes. */
  upper: SizeRange;
}

// tolerance_segments.size_gt / size_le are DECIMAL(7,2): do every comparison
// in whole hundredths so 1.15 or 0.1 + 0.2 style float noise can't matter.
const SCALE = 100;
const toCents = (n: number): number => Math.round(n * SCALE);
const fromCents = (c: number): number => c / SCALE;
const hasAtMostTwoDecimals = (n: number): boolean => Math.abs(n * SCALE - Math.round(n * SCALE)) < 1e-6;

// tolerance_segments.code is VARCHAR(16).
const MAX_CODE_LENGTH = 16;

export function formatSize(n: number): string {
  return String(Number(n.toFixed(2)));
}

/** Same wording as the 總覽 page's range column: "0 < 尺寸 ≤ 1.5". */
export function describeRange(range: SizeRange): string {
  return `${formatSize(range.size_gt)} < 尺寸 ≤ ${formatSize(range.size_le)}`;
}

function labelOf(code: string): string {
  return code.trim() || "（未填代碼）";
}

function fail(reason: SplitFailureReason, message: string): SplitFailure {
  return { ok: false, reason, message };
}

/** The distinct (shape, param) pairs present, in first-seen order. */
export function listGroups(rows: SplitRow[]): SplitGroup[] {
  const seen = new Set<string>();
  const groups: SplitGroup[] = [];
  for (const r of rows) {
    if (!r.shape.trim() || !r.shape_param.trim()) continue;
    const key = JSON.stringify([r.shape, r.shape_param]);
    if (seen.has(key)) continue;
    seen.add(key);
    groups.push({ shape: r.shape, shape_param: r.shape_param });
  }
  return groups;
}

/**
 * Work out what cutting group (shape, shapeParam) at `at` would do, or why it
 * can't be done. Never mutates `rows`; rows with an unfinished range (a blank
 * new row) are ignored.
 */
export function planSplit(
  rows: SplitRow[],
  shape: string,
  shapeParam: string,
  at: number | null,
): SplitPlan | SplitFailure {
  if (at === null || Number.isNaN(at)) return fail("no-number", "請輸入分段點的數值");
  if (!hasAtMostTwoDecimals(at)) return fail("too-many-decimals", "分段點最多只能有 2 位小數");
  const atC = toCents(at);

  const members: { index: number; row: SplitRow; gt: number; le: number }[] = [];
  rows.forEach((row, index) => {
    if (row.shape !== shape || row.shape_param !== shapeParam) return;
    if (row.size_gt === null || row.size_le === null) return;
    members.push({ index, row, gt: toCents(row.size_gt), le: toCents(row.size_le) });
  });
  if (members.length === 0) {
    return fail("no-group", `「${shape}／${shapeParam}」還沒有任何尺寸段，請先用「新增一段」建立第一段`);
  }

  const containing = members.filter((m) => m.gt < atC && atC < m.le);
  if (containing.length > 1) {
    const codes = containing.map((m) => labelOf(m.row.code)).join("、");
    return fail("overlap", `${formatSize(at)} 同時落在 ${codes} 的範圍內：這一組的尺寸段本來就有重疊，請先修正`);
  }

  if (containing.length === 0) {
    const touching = members.filter((m) => m.gt === atC || m.le === atC);
    if (touching.length > 0) {
      const codes = touching.map((m) => labelOf(m.row.code)).join("、");
      return fail("at-boundary", `${formatSize(at)} 已經是 ${codes} 的界線，不需要再切`);
    }
    const lowest = Math.min(...members.map((m) => m.gt));
    const highest = Math.max(...members.map((m) => m.le));
    if (atC < lowest || atC > highest) {
      return fail(
        "out-of-range",
        `${formatSize(at)} 超出這一組現有的範圍（${formatSize(fromCents(lowest))}–${formatSize(fromCents(highest))}），` +
          "要延伸範圍請用「新增一段」",
      );
    }
    return fail("in-gap", `${formatSize(at)} 落在現有尺寸段之間的空隙，請用「新增一段」補上`);
  }

  const target = containing[0];
  return {
    ok: true,
    index: target.index,
    code: target.row.code,
    at: fromCents(atC),
    original: { size_gt: fromCents(target.gt), size_le: fromCents(target.le) },
    lower: { size_gt: fromCents(target.gt), size_le: fromCents(atC) },
    upper: { size_gt: fromCents(atC), size_le: fromCents(target.le) },
  };
}

// "RO-01" -> prefix "RO-", digits "01".
const CODE_PATTERN = /^(.*?)(\d+)$/;

function parseCode(code: string): { prefix: string; digits: string } | null {
  const m = CODE_PATTERN.exec(code.trim());
  return m ? { prefix: m[1], digits: m[2] } : null;
}

/**
 * A code for the new segment, in the style the group already uses: its most
 * common "prefix + running number" shape with the number after the highest
 * one in use (codes are unique across *all* groups, so every row counts).
 * Codes are only identifiers -- nothing is renumbered, so the new segment's
 * code won't follow size order. Returns "" when the group has no code in that
 * shape to copy from.
 */
export function suggestCode(rows: SplitRow[], shape: string, shapeParam: string): string {
  const prefixCounts = new Map<string, number>();
  for (const r of rows) {
    if (r.shape !== shape || r.shape_param !== shapeParam) continue;
    const parsed = parseCode(r.code);
    if (parsed) prefixCounts.set(parsed.prefix, (prefixCounts.get(parsed.prefix) ?? 0) + 1);
  }
  if (prefixCounts.size === 0) return "";

  let prefix = "";
  let best = 0;
  for (const [candidate, count] of prefixCounts) {
    if (count > best) {
      prefix = candidate;
      best = count;
    }
  }

  const taken = new Set<string>();
  let highest = 0;
  let width = 0;
  for (const r of rows) {
    taken.add(r.code.trim().toLowerCase());
    const parsed = parseCode(r.code);
    if (parsed?.prefix === prefix) {
      highest = Math.max(highest, Number(parsed.digits));
      width = Math.max(width, parsed.digits.length);
    }
  }

  let next = highest + 1;
  let candidate = prefix + String(next).padStart(width, "0");
  while (taken.has(candidate.toLowerCase())) {
    next += 1;
    candidate = prefix + String(next).padStart(width, "0");
  }
  return candidate;
}

/** Why `code` can't be used for a new segment, or null when it can. */
export function codeProblem(code: string, rows: SplitRow[]): string | null {
  const trimmed = code.trim();
  if (!trimmed) return "請填新段的代碼";
  if (trimmed.length > MAX_CODE_LENGTH) return `代碼不可超過 ${MAX_CODE_LENGTH} 個字`;
  // The column's collation is case-insensitive, so "ro-03" collides with "RO-03".
  const lowered = trimmed.toLowerCase();
  if (rows.some((r) => r.code.trim().toLowerCase() === lowered)) return `代碼 ${trimmed} 已經存在`;
  return null;
}

/** The range of a segment, or null while it isn't (properly) filled in. */
export function rangeOf(row: SplitRow): SizeRange | null {
  const { size_gt, size_le } = row;
  return size_gt !== null && size_le !== null && size_gt < size_le ? { size_gt, size_le } : null;
}

export function sameGroup(a: SplitGroup, b: SplitGroup): boolean {
  return a.shape === b.shape && a.shape_param === b.shape_param;
}

export interface MergeOption<T> {
  lower: T;
  upper: T;
  /** What the two cover together. */
  range: SizeRange;
}

/**
 * The merges `target` can take part in: with the segment of its group that
 * ends where it starts, and with the one that starts where it ends. Only those
 * two -- joining segments that don't touch would silently give the sizes in
 * between a tolerance nobody decided on.
 */
export function planMerge<T extends SplitRow>(rows: T[], target: T): MergeOption<T>[] {
  const mine = rangeOf(target);
  if (!mine) return [];
  const options: MergeOption<T>[] = [];
  for (const row of rows) {
    const other = rangeOf(row);
    if (!other || !sameGroup(row, target)) continue;
    if (toCents(other.size_le) === toCents(mine.size_gt)) {
      options.push({ lower: row, upper: target, range: { size_gt: other.size_gt, size_le: mine.size_le } });
    } else if (toCents(other.size_gt) === toCents(mine.size_le)) {
      options.push({ lower: target, upper: row, range: { size_gt: mine.size_gt, size_le: other.size_le } });
    }
  }
  return options.sort((a, b) => a.range.size_gt - b.range.size_gt);
}

/** The parts of `range` that none of `rows` covers, smallest first. */
export function uncoveredSizes(range: SizeRange, rows: SplitRow[]): SizeRange[] {
  const covering = rows
    .map(rangeOf)
    .filter((r) => r !== null)
    .map((r) => ({ gt: toCents(r.size_gt), le: toCents(r.size_le) }))
    .sort((a, b) => a.gt - b.gt);
  const end = toCents(range.size_le);
  let from = toCents(range.size_gt);
  const bare: SizeRange[] = [];
  for (const { gt, le } of covering) {
    if (le <= from) continue;
    if (gt >= end) break;
    if (gt > from) bare.push({ size_gt: fromCents(from), size_le: fromCents(gt) });
    from = le;
  }
  if (from < end) bare.push({ size_gt: fromCents(from), size_le: fromCents(end) });
  return bare;
}
