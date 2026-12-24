// The rules behind the 公差清單 page (pages/ToleranceView.vue): what counts as
// changed, what a save sends, and what 合併 and 刪除 do to the rows and how
// that is taken back. Plain data in, plain data out, like utils/gridRows.ts;
// the arithmetic on size ranges is in utils/toleranceSplit.ts.
//
// Merging and deleting only mark rows here. 儲存變更 sends all of it, together
// with the edits, as one batch that is stored completely or not at all.

import type {
  ToleranceSegmentDelete,
  ToleranceSegmentListItem,
  ToleranceSegmentSavePayload,
} from "@/types/api";

import { type SortOrder, sortRows } from "./sortRows";
import {
  describeRange,
  type MergeOption,
  rangeOf,
  sameGroup,
  type SizeRange,
  type SplitGroup,
  type SplitPlan,
  type SplitRow,
  uncoveredSizes,
} from "./toleranceSplit";

export interface TolerancePair {
  tol_minus: number | null;
  tol_plus: number | null;
}

export interface SegmentData extends SplitRow {
  /** By process state. */
  cells: Record<string, TolerancePair>;
}

interface Merge {
  /** uid of the segment that took over the sizes. */
  into: number;
  /** Merges into one segment are undone last one first. */
  order: number;
  /** That segment's range, before and after. */
  before: SizeRange;
  after: SizeRange;
}

export interface ToleranceRow extends SegmentData {
  /** Identity on this page: a new row has no id yet, and codes can be edited. */
  uid: number;
  id: number | null;
  version: number | null;
  updated_by: string;
  updated_at: string;
  /** As the server sent it; null for a row added here. */
  loaded: SegmentData | null;
  /** Goes with the next save. */
  deleted: boolean;
  /** Set when it was a merge that marked it for deletion. */
  merge: Merge | null;
  /** What it was when 插入分段點 cut it off from another segment. */
  cutOff: SplitRow | null;
}

export interface ToleranceFilter {
  /** groupLabel() of the group to show; "" for all. */
  group: string;
  keyword: string;
  sortColumn: string | null;
  sortOrder: SortOrder;
}

let lastUid = 0;
let lastMerge = 0;

function copyCells(cells: Record<string, TolerancePair>): Record<string, TolerancePair> {
  return Object.fromEntries(Object.entries(cells).map(([state, pair]) => [state, { ...pair }]));
}

function blankCells(states: string[]): Record<string, TolerancePair> {
  return Object.fromEntries(states.map((state) => [state, { tol_minus: null, tol_plus: null }]));
}

export function loadedSegment(item: ToleranceSegmentListItem, states: string[]): ToleranceRow {
  const cells = blankCells(states);
  for (const v of item.values) cells[v.process_state] = { tol_minus: v.tol_minus, tol_plus: v.tol_plus };
  const { code, shape, shape_param, size_gt, size_le } = item;
  const data: SegmentData = { code, shape, shape_param, size_gt, size_le, cells };
  return {
    ...data,
    cells: copyCells(cells),
    uid: ++lastUid,
    id: item.id,
    version: item.version,
    updated_by: item.updated_by,
    updated_at: item.updated_at,
    loaded: data,
    deleted: false,
    merge: null,
    cutOff: null,
  };
}

export function newSegment(states: string[], values: Partial<SegmentData> = {}): ToleranceRow {
  return {
    code: "",
    shape: "",
    shape_param: "",
    size_gt: null,
    size_le: null,
    ...values,
    cells: values.cells ? copyCells(values.cells) : blankCells(states),
    uid: ++lastUid,
    id: null,
    version: null,
    updated_by: "",
    updated_at: "",
    loaded: null,
    deleted: false,
    merge: null,
    cutOff: null,
  };
}

// ---- single cells --------------------------------------------------------
// Named the way the backend names them when it refuses one: "code", "size_gt",
// "冷抽中間品.tol_minus".

const TEXT_COLUMNS = ["code", "shape", "shape_param"];
const SIZE_COLUMNS = ["size_gt", "size_le"];

export function isTextColumn(column: string): boolean {
  return TEXT_COLUMNS.includes(column);
}

const cellColumns = (data: SegmentData): string[] => [
  ...TEXT_COLUMNS,
  ...SIZE_COLUMNS,
  ...Object.keys(data.cells).flatMap((state) => [`${state}.tol_minus`, `${state}.tol_plus`]),
];

export function cellValue(data: SegmentData, column: string): string | number | null {
  const dot = column.lastIndexOf(".");
  if (dot === -1) return data[column as keyof SplitRow];
  const pair = data.cells[column.slice(0, dot)];
  return pair ? pair[column.slice(dot + 1) as keyof TolerancePair] : null;
}

export function setCellValue(data: SegmentData, column: string, value: string | number | null): void {
  const dot = column.lastIndexOf(".");
  const target = dot === -1 ? data : data.cells[column.slice(0, dot)];
  Object.assign(target, { [column.slice(dot + 1)]: value });
}

const textOf = (value: string | number | null): string => String(value ?? "").trim();

export function isCellChanged(row: ToleranceRow, column: string): boolean {
  if (row.loaded === null) return false;
  return textOf(cellValue(row, column)) !== textOf(cellValue(row.loaded, column));
}

// ---- what a save would do ------------------------------------------------

type Change = "added" | "edited" | "deleted" | null;

function changeOf(row: ToleranceRow): Change {
  if (row.loaded === null) {
    // Merged away again, or never filled in: nothing to store.
    const blank = cellColumns(row).every((column) => textOf(cellValue(row, column)) === "");
    return row.deleted || blank ? null : "added";
  }
  if (row.deleted) return "deleted";
  return cellColumns(row).some((column) => isCellChanged(row, column)) ? "edited" : null;
}

/** 「修改 2 段、新增 1 段、刪除 1 段」, or "" when there is nothing to save. */
export function describeToleranceChanges(rows: ToleranceRow[]): string {
  const count = (kind: Change): number => rows.filter((row) => changeOf(row) === kind).length;
  const parts: [string, number][] = [
    ["修改", count("edited")],
    ["新增", count("added")],
    ["刪除", count("deleted")],
  ];
  return parts
    .filter(([, n]) => n > 0)
    .map(([what, n]) => `${what} ${n} 段`)
    .join("、");
}

export interface ToleranceSavePlan {
  segments: ToleranceSegmentSavePayload[];
  /** The row each entry of `segments` came from. */
  uids: number[];
  deleted: ToleranceSegmentDelete[];
}

export function planToleranceSave(rows: ToleranceRow[]): ToleranceSavePlan {
  const plan: ToleranceSavePlan = { segments: [], uids: [], deleted: [] };
  for (const row of rows) {
    const change = changeOf(row);
    if (change === "deleted" && row.loaded && row.id !== null && row.version !== null) {
      plan.deleted.push({ id: row.id, version: row.version, code: row.loaded.code });
    } else if (change === "added" || change === "edited") {
      const { id, version, code, shape, shape_param, size_gt, size_le } = row;
      const values = Object.entries(row.cells)
        // One of the two alone is sent as it is: the server says which one is missing.
        .filter(([, pair]) => pair.tol_minus !== null || pair.tol_plus !== null)
        .map(([process_state, pair]) => ({ process_state, ...pair }));
      plan.segments.push({ id, version, code, shape, shape_param, size_gt, size_le, values });
      plan.uids.push(row.uid);
    }
  }
  return plan;
}

// ---- 插入分段點, 合併 and 刪除 ----------------------------------------------

/** Cut `target` as planned; returns the new segment, which takes the upper
 * half and, to begin with, the same tolerances. */
export function applySplit(rows: ToleranceRow[], target: ToleranceRow, plan: SplitPlan, code: string): ToleranceRow {
  const { shape, shape_param, cells } = target;
  const cutOff: SplitRow = { code, shape, shape_param, ...plan.upper };
  const created = { ...newSegment([], { ...cutOff, cells }), cutOff };
  target.size_le = plan.lower.size_le;
  rows.splice(rows.findIndex((r) => r.uid === target.uid) + 1, 0, created);
  return created;
}

/** `keep` takes over the sizes of the other one, which goes. */
export function applyMerge(option: MergeOption<ToleranceRow>, keep: ToleranceRow): void {
  const drop = option.lower.uid === keep.uid ? option.upper : option.lower;
  const before = rangeOf(keep);
  if (!before) return;
  drop.deleted = true;
  drop.merge = { into: keep.uid, order: ++lastMerge, before, after: option.range };
  Object.assign(keep, option.range);
}

function mergedInto(rows: ToleranceRow[], keeper: ToleranceRow, after = 0): ToleranceRow[] {
  const order = (row: ToleranceRow): number => row.merge?.order ?? 0;
  return rows
    .filter((row) => row.merge?.into === keeper.uid && order(row) > after)
    .sort((a, b) => order(b) - order(a));
}

/**
 * Take back that `row` is to be deleted. If a merge did that, the segment that
 * took over its sizes gives them back -- unless its range was edited since, in
 * which case it is left alone and its code is returned, for the user to check.
 */
export function restoreRow(rows: ToleranceRow[], row: ToleranceRow): string[] {
  const { merge } = row;
  row.deleted = false;
  row.merge = null;
  const keeper = merge && rows.find((r) => r.uid === merge.into);
  if (!keeper) return [];
  // In reverse: first what became of the keeper itself, then what it took over later.
  const untouched = keeper.merge ? restoreRow(rows, keeper) : [];
  for (const later of mergedInto(rows, keeper, merge.order)) untouched.push(...restoreRow(rows, later));
  if (keeper.size_gt === merge.after.size_gt && keeper.size_le === merge.after.size_le) {
    Object.assign(keeper, merge.before);
  } else if (!untouched.includes(keeper.code)) {
    untouched.push(keeper.code);
  }
  return untouched;
}

/**
 * Drop a row that was never stored. Whatever had been merged into it comes
 * back, and if it was cut off from another segment, the one that now ends at
 * the cut gets the sizes back -- otherwise they would be left covered by
 * nothing.
 */
export function removeNewRow(rows: ToleranceRow[], row: ToleranceRow): ToleranceRow[] {
  for (const merged of mergedInto(rows, row)) restoreRow(rows, merged);
  const { cutOff } = row;
  const taken = cutOff && rangeOf(cutOff);
  if (taken) {
    const others = rows.filter((r) => r.uid !== row.uid && !r.deleted && sameGroup(r, cutOff));
    const below = others.find((r) => r.size_le === taken.size_gt);
    const bare = uncoveredSizes(taken, others)[0];
    if (below && bare?.size_gt === taken.size_gt) below.size_le = bare.size_le;
  }
  return rows.filter((r) => r.uid !== row.uid);
}

export function groupLabel(group: SplitGroup): string {
  return `${group.shape}／${group.shape_param}`;
}

function signed(value: number | null, sign: string): string {
  if (value === null) return "—";
  return value === 0 ? "0" : `${sign}${value}`;
}

/** "-0.05 ／ +0.02"; "—" while neither is filled in. */
export function toleranceText(pair: TolerancePair | undefined): string {
  if (!pair || (pair.tol_minus === null && pair.tol_plus === null)) return "—";
  return `${signed(pair.tol_minus, "-")} ／ ${signed(pair.tol_plus, "+")}`;
}

/** Sizes that had a tolerance before and won't have one once `row` is gone. */
function sizesLeftBare(rows: ToleranceRow[], row: ToleranceRow): SizeRange[] {
  const { loaded } = row;
  const range = loaded && rangeOf(loaded);
  if (!range) return [];
  const others = rows.filter((r) => r.uid !== row.uid && !r.deleted && sameGroup(r, loaded));
  return uncoveredSizes(range, others);
}

/** What deleting one segment means, for the question asked before marking it. */
export function describeDeletion(rows: ToleranceRow[], row: ToleranceRow): string {
  const bare = sizesLeftBare(rows, row);
  if (!row.loaded || bare.length === 0) return "";
  return `${groupLabel(row.loaded)} 的 ${bare.map(describeRange).join("、")} 就沒有公差了。`;
}

/** One line per segment the next save deletes, for the last question before it. */
export function describeDeletions(rows: ToleranceRow[]): string[] {
  return rows.flatMap((row) => {
    const range = row.loaded && rangeOf(row.loaded);
    if (!row.deleted || !row.loaded || !range) return [];
    const keeper = rows.find((r) => r.uid === row.merge?.into);
    const bare = sizesLeftBare(rows, row);
    const outcome = bare.length
      ? `刪除後 ${bare.map(describeRange).join("、")} 沒有公差`
      : keeper && !keeper.deleted
        ? `併入 ${keeper.code}`
        : "其他段已涵蓋這段尺寸";
    return [`${row.loaded.code}（${groupLabel(row.loaded)}，${describeRange(range)}）：${outcome}`];
  });
}

// ---- what is shown -------------------------------------------------------

/**
 * The rows to show, in order. Like the generic table: what is typed never
 * makes a row move or vanish, and anything the next save would touch is always
 * shown. A number also finds the segments whose range contains it.
 */
export function visibleTolerances(rows: ToleranceRow[], filter: ToleranceFilter): ToleranceRow[] {
  const words = filter.keyword.toLowerCase().split(/\s+/).filter(Boolean);
  const matches = (row: ToleranceRow): boolean => {
    const { loaded } = row;
    if (loaded === null || changeOf(row) !== null) return true;
    if (filter.group && groupLabel(loaded) !== filter.group) return false;
    const text = `${loaded.code} ${loaded.shape} ${loaded.shape_param} ${row.updated_by}`.toLowerCase();
    const range = rangeOf(loaded);
    return words.every((word) => {
      const size = Number(word);
      const covered = range !== null && size > range.size_gt && size <= range.size_le;
      return text.includes(word) || covered;
    });
  };

  const { sortColumn } = filter;
  const shown = rows.filter(matches);
  if (!sortColumn) return shown;
  const valueOf = (row: ToleranceRow): unknown =>
    sortColumn === "updated_at" ? row.updated_at : row.loaded && cellValue(row.loaded, sortColumn);
  return sortRows(shown, filter.sortOrder, valueOf, SIZE_COLUMNS.includes(sortColumn));
}
