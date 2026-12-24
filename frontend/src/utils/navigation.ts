// The menu. Grouped by what the data is about; which tables exist, and what
// they are called, comes from the database.

import type { GridListItem } from "@/types/api";

import { CONSOLE } from "./tablePages";

export interface NavLink {
  label: string;
  to: string;
}

export interface NavGroup {
  label: string;
  links: NavLink[];
}

export type NavEntry = NavLink | NavGroup;

const ITEM_GRIDS = ["prop_items"];
const MATERIAL_GRIDS = ["anneal_cus"];
const SHAPE_GRIDS = ["corner_radius", "bar_form", "coil_form"];
const PLACED = new Set([...ITEM_GRIDS, ...MATERIAL_GRIDS, ...SHAPE_GRIDS]);

const page = (label: string, path: string): NavLink => ({ label, to: `${CONSOLE}/${path}` });
const gridLink = (grid: GridListItem): NavLink => page(grid.title, `grids/${grid.grid_code}`);

export function navEntries(grids: GridListItem[], isAdmin: boolean): NavEntry[] {
  const named = (codes: string[]): NavLink[] =>
    codes.flatMap((code) => grids.filter((g) => g.grid_code === code).map(gridLink));

  const entries: NavEntry[] = [
    { label: "主控台", to: CONSOLE },
    {
      label: "查詢",
      links: [page("預設值查詢", "lookup"), page("總覽", "overview"), page("修改紀錄", "change-log")],
    },
    { label: "管理項目", links: [page("管理項目", "items"), ...named(ITEM_GRIDS)] },
    {
      label: "材質",
      links: [
        page("鋼種清單", "steel-grades"),
        ...named(MATERIAL_GRIDS),
        page("併爐分組", "furnace-groups"),
        page("退火規範", "anneal-report"),
      ],
    },
    { label: "型體與尺寸", links: [page("公差清單", "tolerances"), ...named(SHAPE_GRIDS)] },
    // Including any table that is set up later: it shows up by itself.
    { label: "其他預設值", links: grids.filter((g) => !PLACED.has(g.grid_code)).map(gridLink) },
  ];
  if (isAdmin) entries.push(page("使用者管理", "admin/users"));
  return entries.filter((e) => !("links" in e) || e.links.length > 0);
}

function isCurrentLink(link: NavLink, path: string): boolean {
  // 主控台 is the beginning of every other address.
  return path === link.to || (link.to !== CONSOLE && path.startsWith(`${link.to}/`));
}

export function isCurrent(entry: NavEntry, path: string): boolean {
  return "links" in entry ? entry.links.some((l) => isCurrentLink(l, path)) : isCurrentLink(entry, path);
}
