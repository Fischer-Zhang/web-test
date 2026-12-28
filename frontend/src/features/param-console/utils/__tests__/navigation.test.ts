import { describe, expect, it } from "vitest";

import { isCurrent } from "@/utils/menu";

import type { GridListItem, OverviewRow } from "../../types";
import { navEntries } from "../navigation";
import { overviewLink, recordLink, recordOf, tableGroups, tablePage } from "../tablePages";

const grid = (grid_code: string, title: string, table_name = grid_code): GridListItem => ({
  grid_code,
  title,
  table_name,
  subtitle: null,
});

const GRIDS = [
  grid("anneal_cus", "退火客製", "anneal_preset_custom"),
  grid("corner_radius", "R角大小"),
  grid("packing", "包裝方式", "preset_packing_methods"),
  grid("prop_items", "性質項目維護"),
];

const outline = (grids: GridListItem[], isAdmin = false) =>
  Object.fromEntries(navEntries(grids, isAdmin).map((e) => [e.label, "links" in e ? e.links.map((l) => l.label) : e.to]));

describe("the menu", () => {
  it("puts every table where it belongs, under the name the database gives it", () => {
    expect(outline(GRIDS)).toMatchObject({
      主控台: "/param-console",
      管理項目: ["管理項目", "性質項目維護"],
      材質: ["鋼種清單", "退火客製", "併爐分組", "退火規範"],
      型體與尺寸: ["公差清單", "R角大小"],
      其他預設值: ["包裝方式"],
    });
  });

  it("shows a table that was set up later without anyone changing the program", () => {
    expect(outline([...GRIDS, grid("brand_new", "新的表")])["其他預設值"]).toEqual(["包裝方式", "新的表"]);
  });

  it("works before the tables are known, without an empty group", () => {
    const menu = outline([]);
    expect(menu["材質"]).toContain("鋼種清單");
    expect(menu).not.toHaveProperty("其他預設值");
  });

  it("offers 使用者管理 to administrators only", () => {
    expect(outline(GRIDS)).not.toHaveProperty("使用者管理");
    expect(outline(GRIDS, true)).toHaveProperty("使用者管理");
  });

  it("marks where one is", () => {
    const at = (path: string) => navEntries(GRIDS, true).filter((e) => isCurrent(e, path)).map((e) => e.label);
    expect(at("/param-console")).toEqual(["主控台"]);
    expect(at("/param-console/steel-grades/12")).toEqual(["材質"]);
    expect(at("/param-console/grids/corner_radius")).toEqual(["型體與尺寸"]);
    expect(at("/param-console/items")).toEqual(["管理項目"]);
  });
});

describe("tables from the database", () => {
  it("are given their page's name and address", () => {
    expect(tablePage("anneal_preset_custom", GRIDS)).toEqual({ label: "退火客製", to: "/param-console/grids/anneal_cus" });
    expect(tablePage("tolerance_values", GRIDS)).toEqual({ label: "公差值", to: "/param-console/tolerances" });
    expect(tablePage("something_else", GRIDS)).toEqual({ label: "something_else", to: null });
    expect(tablePage("constructor", GRIDS).label).toBe("constructor");
  });

  it("are grouped by what they are about", () => {
    const groups = tableGroups(GRIDS);
    expect(groups.slice(0, 2).map((g) => [g.label, g.tables.length])).toEqual([
      ["鋼種", 3],
      ["公差", 2],
    ]);
    expect(groups.find((g) => g.label === "包裝方式")?.tables).toEqual(["preset_packing_methods"]);
  });
});

describe("records from the database", () => {
  it("are found by the name they have in the change log", () => {
    expect(recordLink("steel_grades", "S10X", GRIDS)).toBe("/param-console/steel-grades?keyword=S10X");
    expect(recordLink("tolerance_segments", "RO-01", GRIDS)).toBe("/param-console/tolerances?focus=RO-01");
    expect(recordLink("corner_radius", "EP/R 01", GRIDS)).toBe(
      "/param-console/grids/corner_radius?focus=EP%2FR%2001",
    );
    expect(recordLink("something_else", "x", GRIDS)).toBeNull();
  });

  it("include their parts, which are logged on their own", () => {
    expect(recordOf("steel_compositions", "S10X|Mn")).toBe("S10X");
    expect(recordLink("tolerance_values", "RO-01|冷抽最終品", GRIDS)).toBe("/param-console/tolerances?focus=RO-01");
    // Here the same character separates the columns of the key.
    expect(recordOf("anneal_preset_custom", "虛構客戶|型1|S10X|3~6|1")).toBe("虛構客戶|型1|S10X|3~6|1");
  });

  it("are linked to from 總覽", () => {
    const row = (source_table: string, source_id: number | null, item_key: string | null): OverviewRow => ({
      source_table,
      source_id,
      item_key,
      status: "啟用",
      category: "",
      subcategory: "",
      target: null,
      item: null,
      range_text: null,
      value_text: null,
      unit: null,
      updated_by: null,
      updated_at: "",
    });
    const to = (...args: Parameters<typeof row>) => overviewLink(row(...args), GRIDS);
    expect(to("steel_compositions", 12, "S10X")).toBe("/param-console/steel-grades/12?section=compositions");
    expect(to("steel_annealing", 12, "S10X")).toBe("/param-console/steel-grades/12?section=annealing");
    expect(to("tolerance_values", 7, "RO-01|冷抽最終品")).toBe("/param-console/tolerances?focus=RO-01");
    expect(to("anneal_preset_custom", null, "甲|乙")).toBe("/param-console/grids/anneal_cus?focus=%E7%94%B2%7C%E4%B9%99");
    expect(to("anneal_preset_custom", null, null)).toBe("/param-console/grids/anneal_cus");
  });
});
