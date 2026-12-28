// The generic table when its rows form a tree, i.e. 性質項目維護: where a row
// hangs, and what a new one starts out with. The server checks the result
// (backend/app/features/param_console/services/grid_engine/tree.py).

import type { GridFieldSchema, GridRowData } from "../types";
import {
  cellText,
  type GridColumn,
  type GridRow,
  isDirty,
  isInactive,
  newRow,
  type RowFilter,
  rowMatcher,
} from "./gridRows";
import { expandedNodes, type TreeNode, treeOf, withAncestors } from "./tree";

export const CODE = "item_code";
export const NAME = "item_name";
const PARENT = "parent_code";
const LEVEL = "level_no";
const SORT = "sort_order";
/** What a new item has in common with the one it was added from. */
const COPIED = ["attr_name", "type_name", "manage_quality", "mgmt_level"];

export function isTreeGrid(fields: GridFieldSchema[]): boolean {
  return [CODE, NAME, PARENT, LEVEL].every((column) => fields.some((f) => f.column_name === column));
}

/** Looks up the row a row hangs below. By what was loaded, so that rows stay
 * where they are while somebody types. */
function parentFinder(rows: GridRow[]): (row: GridRow) => GridRow | null {
  const byCode = new Map(rows.map((r) => [cellText(r.loaded?.[CODE]), r]));
  return (row) => {
    if (row.below !== undefined) return row.below;
    const code = cellText(row.loaded?.[PARENT]);
    return code === "" ? null : (byCode.get(code) ?? null);
  };
}

export function gridTree(rows: GridRow[]): TreeNode<GridRow>[] {
  return treeOf(rows, (row) => row, parentFinder(rows));
}

/** The item right after its code, both staying in sight, with room to indent it. */
export function treeColumns(columns: GridColumn[]): GridColumn[] {
  const rest = columns.filter((c) => c.field.column_name !== NAME);
  const afterCode = rest.findIndex((c) => c.field.column_name === CODE) + 1;
  const name = columns
    .filter((c) => c.field.column_name === NAME)
    .map((c) => ({ ...c, width: Math.min(c.width, 230) + 90, pinned: true }));
  return [...rest.slice(0, afterCode), ...name, ...rest.slice(afterCode)];
}

/** The next free number after the last dash: X-07 gives X-12 if X-11 is the
 * highest there is. "" when the code isn't built that way. */
export function nextCode(sample: string, codes: string[]): string {
  const prefix = sample.slice(0, sample.lastIndexOf("-") + 1);
  if (prefix === "") return "";
  const width = sample.length - prefix.length || 3;
  const numbers = codes
    .filter((code) => code.startsWith(prefix) && /^\d{1,9}$/.test(code.slice(prefix.length)))
    .map((code) => Number(code.slice(prefix.length)));
  return prefix + String(Math.max(0, ...numbers) + 1).padStart(width, "0");
}

export type TreePlace = "child" | "sibling";

/** Why nothing can be added there; "" when it can. */
export function placeProblem(fields: GridFieldSchema[], from: GridRow, place: TreePlace): string {
  if (cellText(from.values[CODE]) === "") return "這一筆還沒有代碼，請先填好代碼。";
  if (place === "child" && isInactive(from)) return "這一筆是停用狀態，要先改成啟用才能新增子項目。";
  const deepest = fields.find((f) => f.column_name === LEVEL)?.max_value ?? null;
  if (place === "child" && deepest !== null && Number(from.values[LEVEL]) >= deepest) {
    return `最多只能有 ${deepest} 層，這一筆底下不能再新增。`;
  }
  return "";
}

/** A new item below `from`, or next to it, filled in as far as it is clear. */
export function newTreeRow(fields: GridFieldSchema[], rows: GridRow[], from: GridRow, place: TreePlace): GridRow {
  const parentOf = parentFinder(rows);
  const parent = place === "child" ? from : parentOf(from);
  const siblings = rows.filter((r) => parentOf(r) === parent && cellText(r.values[SORT]) !== "");
  const lastSort = Math.max(...(siblings.length ? siblings : [from]).map((r) => Number(r.values[SORT]) || 0));

  const values: GridRowData = Object.fromEntries(COPIED.map((c) => [c, from.values[c] ?? ""]));
  values.manage_default = "否";
  values[CODE] = nextCode(
    cellText(from.values[CODE]),
    rows.map((r) => cellText(r.values[CODE])),
  );
  values[LEVEL] = Number(from.values[LEVEL]) + (place === "child" ? 1 : 0);
  values[PARENT] = place === "child" ? cellText(from.values[CODE]) : cellText(from.values[PARENT]);
  values[SORT] = lastSort + 1;
  return { ...newRow(fields, values), below: parent };
}

/** The code of a new row was changed: the new rows below it have to follow.
 * (Codes that are in the database already can't be changed.) */
export function followNewCode(rows: GridRow[], row: GridRow): void {
  for (const r of rows) if (r.below === row) r.values[PARENT] = cellText(row.values[CODE]);
}

/**
 * What to show. A filter keeps the items above a match, collapsing hides what
 * is below; neither ever hides a row with unsaved edits.
 */
export function visibleTree(
  fields: GridFieldSchema[],
  nodes: TreeNode<GridRow>[],
  filter: RowFilter,
  isCollapsed: (row: GridRow) => boolean,
): TreeNode<GridRow>[] {
  const matching = withAncestors(nodes, rowMatcher(fields, filter));
  // While searching, everything found is shown.
  if (filter.keyword.trim() !== "") return matching;
  const open = new Set(expandedNodes(matching, isCollapsed).map((n) => n.item));
  return withAncestors(matching, (row) => open.has(row) || isDirty(fields, row));
}
