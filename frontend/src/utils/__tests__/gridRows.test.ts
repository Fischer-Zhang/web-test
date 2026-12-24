import { describe, expect, it } from "vitest";

import type { GridFieldSchema } from "@/types/api";

import { cellProblem, collectCellProblems } from "../cellProblems";
import {
  describeGridChanges,
  gridColumns,
  isBlankNewRow,
  isChanged,
  isDirty,
  isEditable,
  loadedRow,
  newRow,
  planGridSave,
  type RowFilter,
  visibleRows,
} from "../gridRows";

function field(column_name: string, extra: Partial<GridFieldSchema> = {}): GridFieldSchema {
  return {
    column_name,
    label: column_name,
    data_type: "T",
    edit_mode: "Y",
    is_required: false,
    min_value: null,
    max_value: null,
    is_key: false,
    list_values: null,
    order_group: null,
    order_seq: null,
    group_required: false,
    width: 10,
    max_length: null,
    decimals: null,
    ...extra,
  };
}

// The shape of 退火客製: identifying columns that can only be set on a new row.
const FIELDS = [
  field("customer", { edit_mode: "NEW", is_key: true, width: 24 }),
  field("size", { edit_mode: "NEW", is_key: true, data_type: "N" }),
  field("temp", { data_type: "I" }),
  field("note"),
  field("is_active", { data_type: "A" }),
  field("updated_by", { data_type: "C", edit_mode: "N" }),
];

const load = (customer: string, size: number, temp: number, extra = {}) =>
  loadedRow({ customer, size, temp, note: null, is_active: "啟用", updated_by: "x", ...extra });

const ALL: RowFilter = { keyword: "", activeOnly: false, sortColumn: null, sortOrder: null };

describe("what counts as changed", () => {
  it("compares numbers as numbers and ignores surrounding blanks", () => {
    const row = load("甲", 16, 700, { note: "a" });
    Object.assign(row.values, { temp: "700.0", note: " a " });
    expect(isDirty(FIELDS, row)).toBe(false);
    row.values.temp = "701";
    expect(FIELDS.filter((f) => isChanged(f, row)).map((f) => f.column_name)).toEqual(["temp"]);
  });

  it("treats null and a cleared box alike, but text in a number box as a change", () => {
    const row = load("甲", 16, 700);
    row.values.note = "";
    expect(isDirty(FIELDS, row)).toBe(false);
    row.values.temp = "abc";
    expect(isDirty(FIELDS, row)).toBe(true);
  });

  it("doesn't mix up blank and zero", () => {
    const row = load("甲", 16, 700, { temp: null });
    row.values.temp = "0";
    expect(isDirty(FIELDS, row)).toBe(true);
  });

  it("only lets the identifying columns be typed on a new row", () => {
    expect(isEditable(FIELDS[0], load("甲", 16, 700))).toBe(false);
    expect(isEditable(FIELDS[0], newRow(FIELDS))).toBe(true);
    expect(isEditable(FIELDS[5], newRow(FIELDS))).toBe(false);
  });
});

describe("planGridSave", () => {
  it("sends only what changed, with the row as loaded next to it", () => {
    const [a, b] = [load("甲", 16, 700), load("乙", 20, 710)];
    b.values.temp = "720";
    expect(planGridSave(FIELDS, [a, b])).toEqual({
      uids: [b.uid],
      rows: [
        {
          is_new: false,
          values: { temp: "720", note: null, is_active: "啟用" },
          snapshot: { customer: "乙", size: 20, temp: 710, note: null, is_active: "啟用" },
        },
      ],
    });
  });

  it("sends a new row without the read-only columns, and skips a blank one", () => {
    const blank = newRow(FIELDS);
    const filled = newRow(FIELDS, { customer: "丙" });
    expect(isBlankNewRow(FIELDS, blank)).toBe(true);
    expect(planGridSave(FIELDS, [blank, filled])).toEqual({
      uids: [filled.uid],
      rows: [{ is_new: true, values: { customer: "丙", size: "", temp: "", note: "", is_active: "啟用" } }],
    });
  });

  it("sends a cleared dropdown as null instead of leaving it out", () => {
    const row = load("甲", 16, 700, { note: "a" });
    row.values.note = undefined as unknown as null;
    expect(planGridSave(FIELDS, [row]).rows[0].values).toHaveProperty("note", null);
  });
});

describe("describeGridChanges", () => {
  it("counts cells and new rows", () => {
    const rows = [load("甲", 16, 700), load("乙", 20, 710), newRow(FIELDS)];
    expect(describeGridChanges(FIELDS, rows)).toBe("");
    Object.assign(rows[0].values, { temp: "1", note: "n" });
    rows[1].values.temp = "2";
    expect(describeGridChanges(FIELDS, rows)).toBe("修改 3 格");
    rows[2].values.customer = "丙";
    expect(describeGridChanges(FIELDS, rows)).toBe("修改 3 格、新增 1 筆");
  });
});

describe("visibleRows", () => {
  const names = (rows: { values: Record<string, unknown> }[]) => rows.map((r) => r.values.customer);

  it("finds every word somewhere in the row", () => {
    const rows = [load("甲廠", 16, 700), load("乙廠", 16, 710), load("甲廠", 20, 720)];
    expect(names(visibleRows(FIELDS, rows, { ...ALL, keyword: " 甲 16 " }))).toEqual(["甲廠"]);
    expect(visibleRows(FIELDS, rows, { ...ALL, keyword: "啟用" })).toHaveLength(3);
  });

  it("never hides a row with unsaved edits, nor a new one", () => {
    const rows = [load("甲", 16, 700), load("乙", 20, 710, { is_active: "停用" }), newRow(FIELDS)];
    const filter = { ...ALL, keyword: "找不到的字", activeOnly: true };
    expect(visibleRows(FIELDS, rows, filter)).toEqual([rows[2]]);
    rows[1].values.temp = "999";
    expect(visibleRows(FIELDS, rows, filter)).toEqual([rows[1], rows[2]]);
  });

  it("keeps a row in view that was switched to 停用 just now", () => {
    const row = load("甲", 16, 700);
    row.values.is_active = "停用";
    expect(visibleRows(FIELDS, [row], { ...ALL, activeOnly: true })).toEqual([row]);
  });

  it("sorts numbers by size, blanks last, new rows at the end", () => {
    const rows = [load("a", 100, 1), load("b", 9, 1), load("c", 20, 1, { size: null }), newRow(FIELDS)];
    const by = (sortOrder: "ascending" | "descending") =>
      names(visibleRows(FIELDS, rows, { ...ALL, sortColumn: "size", sortOrder }));
    expect(by("ascending")).toEqual(["b", "a", "c", ""]);
    expect(by("descending")).toEqual(["a", "b", "c", ""]);
  });

  it("sorts by what was loaded, so a row doesn't jump while it is typed in", () => {
    const rows = [load("a", 1, 10), load("b", 2, 20)];
    rows[0].values.temp = "99";
    expect(names(visibleRows(FIELDS, rows, { ...ALL, sortColumn: "temp", sortOrder: "ascending" }))).toEqual([
      "a",
      "b",
    ]);
  });
});

describe("gridColumns", () => {
  const rows = [load("甲", 16, 700), load("一個名字特別長的客戶與產品", 3, 700)];
  const widthOf = (column: string, of = rows): number =>
    gridColumns(FIELDS, of).find((c) => c.field.column_name === column)?.width ?? 0;

  it("pins the identifying columns, as far as they fit", () => {
    const pinned = (limit?: number): string[] =>
      gridColumns(FIELDS, rows, limit)
        .filter((c) => c.pinned)
        .map((c) => c.field.column_name);
    expect(pinned()).toEqual(["customer", "size"]);
    expect(pinned(250)).toEqual(["customer"]);
  });

  it("makes a column wide enough for its longest value, within bounds", () => {
    expect(widthOf("note", [load("甲", 1, 1, { note: "十二個字的備註十二個字的" })])).toBeGreaterThan(widthOf("note"));
    expect(widthOf("note", [load("甲", 1, 1, { note: "很長".repeat(200) })])).toBe(320);
  });

  it("goes by what was loaded, not by what is being typed", () => {
    const row = load("甲", 1, 1);
    const before = widthOf("note", [row]);
    row.values.note = "很長".repeat(200);
    expect(widthOf("note", [row])).toBe(before);
  });
});

describe("cellProblems", () => {
  it("leads the server's answer back to the cell, until the cell is edited", () => {
    const [a, b] = [load("甲", 16, 700), load("乙", 20, 710)];
    b.values.temp = "99999";
    const plan = planGridSave(FIELDS, [a, b]);
    const valueOf = (uid: number, column: string) => [a, b].find((r) => r.uid === uid)?.values[column];
    const problems = collectCellProblems(
      [{ row: 0, columns: ["temp"], message: "太大" }],
      plan.uids,
      valueOf,
    );
    expect(cellProblem(problems, b.uid, "temp", b.values.temp)).toBe("太大");
    expect(cellProblem(problems, a.uid, "temp", a.values.temp)).toBe("");
    b.values.temp = "720";
    expect(cellProblem(problems, b.uid, "temp", b.values.temp)).toBe("");
  });
});
