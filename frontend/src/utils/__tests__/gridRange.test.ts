import { describe, expect, it } from "vitest";

import type { GridFieldSchema } from "@/types/api";

import { canCut, cutProblem, cutRow, giveBack, rangeText } from "../gridRange";
import { type GridRow, loadedRow, newRow, planGridSave } from "../gridRows";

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

const RANGE = { low: "gt", high: "le" };
const FIELDS = [
  field("code", { edit_mode: "NEW", is_key: true }),
  field("shape", { edit_mode: "NEW" }),
  field("gt", { data_type: "N", decimals: 2 }),
  field("le", { data_type: "N", decimals: 2 }),
  field("radius", { data_type: "N", decimals: 3 }),
  field("is_active", { data_type: "A" }),
  field("updated_by", { edit_mode: "N" }),
];
const load = (code: string, shape: string, gt: number | null, le: number, radius = 0.2): GridRow =>
  loadedRow({ code, shape, gt, le, radius, is_active: "啟用", updated_by: "x" });
const ranges = (rows: GridRow[]) => rows.map((r) => `${r.values.code} ${r.values.gt}-${r.values.le}`);

describe("插入分段點", () => {
  it("cuts the row in two and copies the rest", () => {
    const rows = [load("EPR-01", "偶正形類", 0, 6), load("EPR-02", "偶正形類", 6, 18, 0.3), load("RCR-07", "長方形類", 0, 6)];
    const created = cutRow(FIELDS, RANGE, rows, rows[1], "10.0");
    expect(ranges(rows)).toEqual(["EPR-01 0-6", "EPR-02 6-10", "EPR-03 10-18", "RCR-07 0-6"]);
    expect(planGridSave(FIELDS, rows).rows).toEqual([
      {
        is_new: false,
        values: { gt: 6, le: "10", radius: 0.3, is_active: "啟用" },
        snapshot: { code: "EPR-02", gt: 6, le: 18, radius: 0.3, is_active: "啟用" },
      },
      {
        is_new: true,
        values: { code: "EPR-03", shape: "偶正形類", gt: "10", le: 18, radius: 0.3, is_active: "啟用" },
      },
    ]);
    expect(created.values.updated_by).toBe("");
  });

  it("takes only a point inside the range", () => {
    const row = load("A-1", "圓", 6, 18);
    const problem = (typed: string): string => cutProblem(FIELDS, RANGE, row, typed);
    for (const typed of ["10", "6.01", " １２．５ ", "10.500"]) expect(problem(typed)).toBe("");
    for (const typed of ["6", "18", "5", "99"]) expect(problem(typed)).toContain("6–18");
    for (const typed of ["", "abc", "1e1", "-7"]) expect(problem(typed)).toBe("請輸入數字");
    expect(problem("10.123")).toBe("最多 2 位小數");
  });

  it("isn't for a single size or an unfinished range", () => {
    expect(canCut(RANGE, load("A-1", "圓", 6, 18))).toBe(true);
    expect(canCut(RANGE, load("A-1", "圓", null, 18))).toBe(false);
    expect(canCut(RANGE, newRow(FIELDS))).toBe(false);
    expect(canCut(null, load("A-1", "圓", 6, 18))).toBe(false);
    expect(rangeText(RANGE, load("A-1", "圓", 6, 18.5))).toBe("6–18.5");
  });

  it("gives the sizes back when the new row is removed", () => {
    const rows = [load("A-1", "圓", 0, 30)];
    const second = cutRow(FIELDS, RANGE, rows, rows[0], "10");
    const third = cutRow(FIELDS, RANGE, rows, second, "20");
    // The middle one goes: the last still knows whom to give back to.
    giveBack(RANGE, rows, second);
    rows.splice(rows.indexOf(second), 1);
    expect(ranges(rows)).toEqual(["A-1 0-20", "A-3 20-30"]);
    giveBack(RANGE, rows, third);
    expect(rows[0].values.le).toBe(30);
  });

  it("leaves a range alone that was edited since", () => {
    const rows = [load("A-1", "圓", 0, 30)];
    const created = cutRow(FIELDS, RANGE, rows, rows[0], "10");
    rows[0].values.le = "12";
    giveBack(RANGE, rows, created);
    expect(rows[0].values.le).toBe("12");
  });
});
