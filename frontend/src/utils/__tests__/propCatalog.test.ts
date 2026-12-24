import { describe, expect, it } from "vitest";

import type { CatalogItem, CatalogLink } from "@/types/api";

import { type CatalogFilter, pagesOf, summarize, visibleItems } from "../propCatalog";
import { treeOf } from "../tree";

const item = (code: string, parent: string | null, extra: Partial<CatalogItem> = {}): CatalogItem => ({
  item_code: code,
  parent_code: parent,
  level_no: 1,
  attr_name: "包裝",
  type_name: "包裝方式",
  item_name: `項目${code}`,
  short_name: null,
  manages_quality: false,
  manages_default: false,
  mgmt_level: null,
  default_group: null,
  note: null,
  status: "none",
  active: 0,
  total: 0,
  links: [],
  ...extra,
});

const ITEMS = [
  item("A", null),
  item("A1", "A", { manages_default: true, status: "built", mgmt_level: "關鍵" }),
  item("A2", "A", { manages_default: true, status: "missing" }),
  item("B", null),
  item("B1", "B", { status: "unmanaged", default_group: "搬運" }),
  item("B2", "B", { manages_default: true, status: "built" }),
];

const NONE: CatalogFilter = { keyword: "", status: "", level: "", managedOnly: false };
const show = (filter: Partial<CatalogFilter>, collapsed: string[] = []) =>
  visibleItems(
    treeOf(
      ITEMS,
      (i) => i.item_code,
      (i) => i.parent_code,
    ),
    { ...NONE, ...filter },
    (i) => collapsed.includes(i.item_code),
  )
    .map((n) => n.item.item_code)
    .join(" ");

describe("summarize", () => {
  it("counts the states, and how far the managed ones are", () => {
    const { managed, counts, percent } = summarize(ITEMS);
    expect({ managed, built: counts.built, missing: counts.missing, percent }).toEqual({
      managed: 3,
      built: 2,
      missing: 1,
      percent: 66,
    });
  });

  it("doesn't call it finished while one is missing", () => {
    const almost = Array.from({ length: 300 }, (_, n) =>
      item(`X${n}`, null, { manages_default: true, status: n ? "built" : "missing" }),
    );
    expect(summarize(almost).percent).toBe(99);
    expect(summarize([]).percent).toBe(0);
  });
});

it("filters, always with what is above", () => {
  expect(show({})).toBe("A A1 A2 B B1 B2");
  expect(show({}, ["A"])).toBe("A B B1 B2");
  expect(show({ status: "missing" }, ["A"])).toBe("A A2");
  expect(show({ level: "關鍵" })).toBe("A A1");
  expect(show({ managedOnly: true })).toBe("A A1 A2 B B2");
  expect(show({ keyword: "搬運" })).toBe("B B1");
  expect(show({ keyword: "沒有這種東西" })).toBe("");
});

it("names each page once, and what is wrong with it", () => {
  const link = (source_table: string, problem: string | null = null): CatalogLink => ({
    source_table,
    problem,
    active: problem ? null : 1,
    total: problem ? null : 1,
  });
  expect(pagesOf([link("tolerance_values"), link("tolerance_values", "壞了"), link("gone", "沒有")], [])).toEqual([
    { label: "公差值", to: "/param-console/tolerances", problem: "壞了" },
    { label: "gone", to: null, problem: "沒有" },
  ]);
});
