// 修改紀錄, 總覽 and 管理項目 all get table names from the database. This is
// what those tables are called on the pages, and where they are looked after.

import type { GridListItem, OverviewRow } from "@/types/api";

export const CONSOLE = "/param-console";

export interface TablePage {
  label: string;
  /** Null when there is no page for it. */
  to: string | null;
}

const OWN_PAGES: Record<string, TablePage> = {
  steel_grades: { label: "鋼種", to: `${CONSOLE}/steel-grades` },
  steel_compositions: { label: "鋼種成分", to: `${CONSOLE}/steel-grades` },
  steel_annealing: { label: "鋼種退火條件", to: `${CONSOLE}/steel-grades` },
  tolerance_segments: { label: "公差尺寸段", to: `${CONSOLE}/tolerances` },
  tolerance_values: { label: "公差值", to: `${CONSOLE}/tolerances` },
};

export function tablePage(table: string, grids: GridListItem[]): TablePage {
  if (Object.hasOwn(OWN_PAGES, table)) return OWN_PAGES[table];
  const grid = grids.find((g) => g.table_name === table);
  return grid ? { label: grid.title, to: `${CONSOLE}/grids/${grid.grid_code}` } : { label: table, to: null };
}

export interface TableGroup {
  label: string;
  tables: string[];
}

/** What 修改紀錄 can be narrowed down to: one entry per kind of data, since
 * nobody thinks of a steel grade as three tables. */
export function tableGroups(grids: GridListItem[]): TableGroup[] {
  return [
    { label: "鋼種", tables: ["steel_grades", "steel_compositions", "steel_annealing"] },
    { label: "公差", tables: ["tolerance_segments", "tolerance_values"] },
    ...grids.map((g) => ({ label: g.title, tables: [g.table_name] })),
  ];
}

/**
 * The record that an entry in the change log is about. "RO-01|冷抽最終品" is
 * one tolerance of RO-01 and "S45C|Mn" one element of S45C, while the other
 * tables' keys are several columns joined with the same character.
 */
export function recordOf(table: string, key: string): string {
  return Object.hasOwn(OWN_PAGES, table) ? key.split("|")[0] : key;
}

/** Where to look at that record. */
export function recordLink(table: string, key: string, grids: GridListItem[]): string | null {
  const { to } = tablePage(table, grids);
  if (to === null || key === "") return to;
  // The change log doesn't know a steel grade's number, only its name.
  const query = table.startsWith("steel_") ? "keyword" : "focus";
  return `${to}?${query}=${encodeURIComponent(recordOf(table, key))}`;
}

/** Where to look at (and change) what a row of 總覽 is about. */
export function overviewLink(row: OverviewRow, grids: GridListItem[]): string | null {
  if (row.source_table.startsWith("steel_") && row.source_id !== null) {
    return `${CONSOLE}/steel-grades/${row.source_id}?section=${row.source_table.slice("steel_".length)}`;
  }
  return recordLink(row.source_table, row.item_key ?? "", grids);
}
