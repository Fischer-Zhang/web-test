import { describe, expect, it } from "vitest";
import { reactive } from "vue";

import type { GridFieldSchema, GridRowData } from "@/types/api";

import { gridColumns, type GridRow, loadedRow, newRow, planGridSave, type RowFilter } from "../gridRows";
import {
  followNewCode,
  gridTree,
  isTreeGrid,
  newTreeRow,
  nextCode,
  placeProblem,
  treeColumns,
  visibleTree,
} from "../gridTree";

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

const FIELDS = [
  field("item_code", { edit_mode: "NEW", is_key: true }),
  field("attr_name", { edit_mode: "NEW" }),
  field("type_name", { edit_mode: "NEW" }),
  field("level_no", { edit_mode: "NEW", data_type: "I", max_value: 3 }),
  field("parent_code", { edit_mode: "NEW" }),
  field("item_name"),
  field("manage_quality"),
  field("manage_default"),
  field("mgmt_level"),
  field("sort_order", { data_type: "I" }),
  field("is_active", { data_type: "A" }),
];

const item = (code: string, parent: string | null, level: number, sort: number, extra: GridRowData = {}): GridRow =>
  loadedRow({
    item_code: code,
    attr_name: "包裝",
    type_name: "包裝方式",
    level_no: level,
    parent_code: parent,
    item_name: `項目${code}`,
    manage_quality: "是",
    manage_default: "是",
    mgmt_level: "重要",
    sort_order: sort,
    is_active: "啟用",
    ...extra,
  });

// Two branches; the codes count on through the whole table, as in the real one.
const sample = (): GridRow[] => [
  item("P-01", null, 1, 10),
  item("P-02", "P-01", 2, 20),
  item("P-03", "P-02", 3, 21),
  item("P-04", "P-01", 2, 30),
  item("P-09", null, 1, 90),
];

const ALL: RowFilter = { keyword: "", activeOnly: false, sortColumn: null, sortOrder: null };
const show = (rows: GridRow[], filter = ALL, collapsed: string[] = []) =>
  visibleTree(FIELDS, gridTree(rows), filter, (r) => collapsed.includes(String(r.values.item_code)))
    .map((n) => `${"-".repeat(n.depth - 1)}${n.item.values.item_code}`)
    .join(" ");

it("only takes a table with all of the tree's columns for a tree", () => {
  expect(isTreeGrid(FIELDS)).toBe(true);
  expect(isTreeGrid(FIELDS.filter((f) => f.column_name !== "parent_code"))).toBe(false);
});

describe("nextCode", () => {
  it.each([
    ["P-02", ["P-01", "P-02", "P-11"], "P-12"],
    ["P-009", ["P-009"], "P-010"],
    ["P-99", ["P-99"], "P-100"],
    // Other prefixes and other shapes don't count.
    ["A-B-01", ["A-01", "A-B-01", "A-B-x7", "A-B-02a"], "A-B-02"],
    ["P-x", ["P-x", "P-3"], "P-4"],
    ["P-", ["P-"], "P-001"],
    ["nodash", ["nodash"], ""],
  ])("after %s", (from, codes, expected) => {
    expect(nextCode(from, codes)).toBe(expected);
  });
});

describe("adding to the tree", () => {
  it("fills in a child: one level down, after the last of its siblings", () => {
    const rows = sample();
    const row = newTreeRow(FIELDS, rows, rows[0], "child");
    expect(row.loaded).toBeNull();
    expect(row.values).toMatchObject({
      item_code: "P-10",
      parent_code: "P-01",
      level_no: 2,
      sort_order: 31,
      attr_name: "包裝",
      type_name: "包裝方式",
      manage_quality: "是",
      mgmt_level: "重要",
      // Whether it has a default of its own is for someone to decide.
      manage_default: "否",
      item_name: "",
      is_active: "啟用",
    });
    rows.push(row);
    expect(show(rows)).toBe("P-01 -P-02 --P-03 -P-04 -P-10 P-09");
  });

  it("starts the sorting from the parent when there are no siblings yet", () => {
    const rows = sample();
    expect(newTreeRow(FIELDS, rows, rows[3], "child").values.sort_order).toBe(31);
  });

  it("fills in a sibling, on the top level too", () => {
    const rows = sample();
    const beside = newTreeRow(FIELDS, rows, rows[1], "sibling");
    expect(beside.values).toMatchObject({ item_code: "P-10", parent_code: "P-01", level_no: 2, sort_order: 31 });
    const top = newTreeRow(FIELDS, rows, rows[0], "sibling");
    expect(top.values).toMatchObject({ item_code: "P-10", parent_code: "", level_no: 1, sort_order: 91 });
  });

  it("builds a branch of new rows that stays together when a code is changed", () => {
    const rows: GridRow[] = reactive(sample());
    rows.push(newTreeRow(FIELDS, rows, rows[4], "child"));
    rows.push(newTreeRow(FIELDS, rows, rows[5], "child"));
    rows.push(newTreeRow(FIELDS, rows, rows[6], "sibling"));
    expect(show(rows)).toBe("P-01 -P-02 --P-03 -P-04 P-09 -P-10 --P-11 --P-12");
    expect([rows[6], rows[7]].map((r) => r.values.sort_order)).toEqual([92, 93]);

    rows[5].values.item_code = "P-50";
    followNewCode(rows, rows[5]);
    expect(rows.map((r) => r.values.parent_code)).toEqual([null, "P-01", "P-02", "P-01", null, "P-09", "P-50", "P-50"]);
    expect(show(rows)).toBe("P-01 -P-02 --P-03 -P-04 P-09 -P-50 --P-11 --P-12");
    // The row it hangs below is for this page only.
    const sent = planGridSave(FIELDS, rows).rows;
    expect(sent).toHaveLength(3);
    expect(Object.keys(sent[0])).toEqual(["is_new", "values"]);
  });

  it("says why it can't be done", () => {
    const [top, , deepest] = sample();
    expect(placeProblem(FIELDS, top, "child")).toBe("");
    expect(placeProblem(FIELDS, deepest, "child")).toContain("最多只能有 3 層");
    expect(placeProblem(FIELDS, deepest, "sibling")).toBe("");
    expect(placeProblem(FIELDS, newRow(FIELDS), "child")).toContain("還沒有代碼");
    top.values.is_active = "停用";
    expect(placeProblem(FIELDS, top, "child")).toContain("停用");
  });
});

describe("what is shown", () => {
  it("collapses, and finds things with the way to them", () => {
    const rows = sample();
    expect(show(rows, ALL, ["P-01"])).toBe("P-01 P-09");
    expect(show(rows, { ...ALL, keyword: "項目P-03" })).toBe("P-01 -P-02 --P-03");
    // What was searched for is not hidden again.
    expect(show(rows, { ...ALL, keyword: "項目P-03" }, ["P-01"])).toBe("P-01 -P-02 --P-03");
  });

  it("never hides unsaved edits", () => {
    const rows = sample();
    rows[2].values.item_name = "改名";
    expect(show(rows, ALL, ["P-01"])).toBe("P-01 -P-02 --P-03 P-09");
    expect(show(rows, { ...ALL, keyword: "項目P-09" })).toBe("P-01 -P-02 --P-03 P-09");
  });

  it("leaves out what isn't in use", () => {
    const rows = [...sample(), item("P-20", "P-09", 2, 1, { is_active: "停用" })];
    expect(show(rows)).toContain("-P-20");
    expect(show(rows, { ...ALL, activeOnly: true })).not.toContain("P-20");
  });

  it("keeps the code and the item in sight, next to each other", () => {
    const columns = treeColumns(gridColumns(FIELDS, sample()));
    expect(columns.slice(0, 3).map((c) => [c.field.column_name, c.pinned])).toEqual([
      ["item_code", true],
      ["item_name", true],
      ["attr_name", false],
    ]);
    expect(columns).toHaveLength(FIELDS.length);
  });
});
