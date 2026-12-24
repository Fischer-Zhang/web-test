// The rules behind the generic table page (pages/DynamicGridView.vue): what
// counts as changed, what a save sends, which rows are shown. Plain data in,
// plain data out, so they can be tested without a browser.

import type { GridFieldSchema, GridRowData, GridSaveRowPayload } from "@/types/api";

import { type SortOrder, sortRows } from "./sortRows";

export interface GridRow {
  /** Identity on this page. The record key can't be: a new row has none yet. */
  uid: number;
  values: GridRowData;
  /** As the server sent it; null for a row added here. */
  loaded: GridRowData | null;
  /** Only for a row added to a tree (utils/gridTree.ts): the row it was put
   * below, null for the top level. */
  below?: GridRow | null;
  /** Only for a row that took over part of another's range (utils/gridRange.ts): that row's uid. */
  cutFrom?: number;
}

export interface RowFilter {
  keyword: string;
  activeOnly: boolean;
  sortColumn: string | null;
  sortOrder: SortOrder;
}

const ACTIVE_COLUMN = "is_active";

let lastUid = 0;

export function loadedRow(data: GridRowData): GridRow {
  return { uid: ++lastUid, values: { ...data }, loaded: data };
}

export function newRow(fields: GridFieldSchema[], values: GridRowData = {}): GridRow {
  const blank: GridRowData = {};
  for (const f of fields) blank[f.column_name] = f.data_type === "A" ? "啟用" : "";
  return { uid: ++lastUid, values: { ...blank, ...values }, loaded: null };
}

export function cellText(value: unknown): string {
  return value === null || value === undefined ? "" : String(value).trim();
}

const NUMBER = /^[+-]?(\d+\.?\d*|\.\d+)$/;

/** "16.0" typed over 16 is not a change: the database stores the same. */
export function sameValue(field: GridFieldSchema, a: unknown, b: unknown): boolean {
  const [x, y] = [cellText(a), cellText(b)];
  if (x === y) return true;
  const numeric = field.data_type === "I" || field.data_type === "N";
  return numeric && NUMBER.test(x) && NUMBER.test(y) && Number(x) === Number(y);
}

export function isEditable(field: GridFieldSchema, row: GridRow): boolean {
  return field.edit_mode === "Y" || (field.edit_mode === "NEW" && row.loaded === null);
}

export function isChanged(field: GridFieldSchema, row: GridRow): boolean {
  if (row.loaded === null || field.edit_mode !== "Y") return false;
  return !sameValue(field, row.values[field.column_name], row.loaded[field.column_name]);
}

const insertable = (f: GridFieldSchema): boolean => f.edit_mode === "Y" || f.edit_mode === "NEW";

/** A new row nobody has typed anything into; it is not sent. */
export function isBlankNewRow(fields: GridFieldSchema[], row: GridRow): boolean {
  return (
    row.loaded === null &&
    !fields.some((f) => insertable(f) && f.data_type !== "A" && cellText(row.values[f.column_name]) !== "")
  );
}

export function isDirty(fields: GridFieldSchema[], row: GridRow): boolean {
  return row.loaded === null ? !isBlankNewRow(fields, row) : fields.some((f) => isChanged(f, row));
}

export function isInactive(row: GridRow): boolean {
  return cellText(row.values[ACTIVE_COLUMN]) === "停用";
}

export interface GridSavePlan {
  rows: GridSaveRowPayload[];
  /** The row each entry of `rows` came from: how the server's answer, which
   * goes by position, finds its way back to the right cell. */
  uids: number[];
}

function pick(values: GridRowData, columns: string[]): GridRowData {
  // A cleared <el-select> holds undefined, which JSON would leave out.
  return Object.fromEntries(columns.map((c) => [c, values[c] ?? null]));
}

export function planGridSave(fields: GridFieldSchema[], rows: GridRow[]): GridSavePlan {
  const insertColumns = fields.filter(insertable).map((f) => f.column_name);
  const updateColumns = fields.filter((f) => f.edit_mode === "Y").map((f) => f.column_name);
  const keyColumns = fields.filter((f) => f.is_key).map((f) => f.column_name);

  const plan: GridSavePlan = { rows: [], uids: [] };
  for (const row of rows) {
    if (!isDirty(fields, row)) continue;
    plan.uids.push(row.uid);
    plan.rows.push(
      row.loaded === null
        ? { is_new: true, values: pick(row.values, insertColumns) }
        : {
            is_new: false,
            values: pick(row.values, updateColumns),
            snapshot: pick(row.loaded, [...keyColumns, ...updateColumns]),
          },
    );
  }
  return plan;
}

/** 「修改 3 格、新增 1 筆」, or "" when there is nothing to save. */
export function describeGridChanges(fields: GridFieldSchema[], rows: GridRow[]): string {
  let cells = 0;
  let added = 0;
  for (const row of rows) {
    if (row.loaded === null) added += isBlankNewRow(fields, row) ? 0 : 1;
    else cells += fields.filter((f) => isChanged(f, row)).length;
  }
  return [cells ? `修改 ${cells} 格` : "", added ? `新增 ${added} 筆` : ""].filter(Boolean).join("、");
}

/**
 * Which rows the filter leaves. It goes by the values as loaded, and a row
 * with unsaved edits always stays: what is typed never makes a row vanish,
 * and 儲存 never stores something out of sight.
 */
export function rowMatcher(fields: GridFieldSchema[], filter: RowFilter): (row: GridRow) => boolean {
  const words = filter.keyword.toLowerCase().split(/\s+/).filter(Boolean);
  return (row) => {
    const loaded = row.loaded;
    if (loaded === null) return true;
    const hidden =
      (filter.activeOnly && cellText(loaded[ACTIVE_COLUMN]) === "停用") ||
      !words.every((w) => fields.some((f) => cellText(loaded[f.column_name]).toLowerCase().includes(w)));
    return !hidden || isDirty(fields, row);
  };
}

/** The rows to show, in order. New ones stay at the end, where they were added. */
export function visibleRows(fields: GridFieldSchema[], rows: GridRow[], filter: RowFilter): GridRow[] {
  const shown = rows.filter(rowMatcher(fields, filter));
  const field = fields.find((f) => f.column_name === filter.sortColumn);
  if (!field) return shown;
  const numeric = field.data_type !== "T" && field.data_type !== "A";
  return sortRows(shown, filter.sortOrder, (row) => row.loaded?.[field.column_name], numeric);
}

export interface GridColumn {
  field: GridFieldSchema;
  width: number;
  /** Stays in sight when scrolling sideways. */
  pinned: boolean;
}

// At the tables' 12px: a Chinese character is square, a Latin one about 7px.
function textWidth(text: string): number {
  let width = 0;
  for (const char of text) width += char.charCodeAt(0) > 0xff ? 12 : 7;
  return width;
}

function columnWidth(field: GridFieldSchema, rows: GridRow[]): number {
  if (field.column_name.endsWith("_at")) return 160;
  const cellPadding = 18;
  const label = textWidth(`${field.label} *`) + 24; // 24 for the sort arrows
  const chooses = field.data_type === "A" || field.list_values !== null;
  const box = field.edit_mode !== "Y" ? 0 : chooses ? 28 : 14;
  const content = Math.max(0, ...rows.map((r) => textWidth(cellText(r.loaded?.[field.column_name]))));
  // What the maintainers set for Excel, in Excel's characters, is the least it gets.
  const configured = (field.width ?? 0) * 7;
  return Math.min(Math.max(label, content + box, configured) + cellPadding, 320);
}

/**
 * The columns with their widths. The leading ones that identify a row are
 * pinned to the left, as many as fit without covering half the table.
 */
export function gridColumns(fields: GridFieldSchema[], rows: GridRow[], limit = 430): GridColumn[] {
  let used = 0;
  let pinning = true;
  return fields.map((field) => {
    const width = columnWidth(field, rows);
    used += width;
    pinning &&= field.is_key && used <= limit;
    return { field, width, pinned: pinning };
  });
}
