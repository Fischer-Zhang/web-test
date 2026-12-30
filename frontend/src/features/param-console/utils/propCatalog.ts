// 管理項目: what its states mean, and which items are shown.

import type { CatalogItem, CatalogLink, CatalogStatus, GridListItem } from "../types";
import { tablePage } from "./tablePages";
import { expandedNodes, type TreeNode, withAncestors } from "./tree";

export interface StatusInfo {
  label: string;
  help: string;
  tag: "success" | "warning" | "danger" | "info";
}

export const CATALOG_STATUS: Record<CatalogStatus, StatusInfo> = {
  built: { label: "已建置", tag: "success", help: "有啟用中的資料。" },
  empty: { label: "無資料", tag: "warning", help: "還沒有啟用中的資料，點「資料頁面」去填。" },
  missing: {
    label: "未建置",
    tag: "danger",
    help: "還沒有建立資料頁面，請通知系統管理者。",
  },
  broken: {
    label: "設定有誤",
    tag: "danger",
    help: "這一項的設定有問題，算不出筆數，請通知系統管理者。",
  },
  unmanaged: { label: "有資料（未列管）", tag: "info", help: "有資料，但沒有標記為要管理預設值。" },
  none: { label: "—", tag: "info", help: "" },
};

/** The states worth counting: something is there, or something is to be done. */
export const COUNTED: CatalogStatus[] = ["built", "empty", "missing", "broken"];

export interface CatalogSummary {
  /** Items whose defaults are to be managed. */
  managed: number;
  counts: Record<CatalogStatus, number>;
  /** 已建置 out of `managed`, in percent. Never rounded up to 100. */
  percent: number;
}

export function summarize(items: CatalogItem[]): CatalogSummary {
  const counts = { built: 0, empty: 0, missing: 0, broken: 0, unmanaged: 0, none: 0 };
  for (const item of items) counts[item.status] += 1;
  const managed = items.filter((i) => i.manages_default).length;
  return { managed, counts, percent: managed ? Math.floor((counts.built / managed) * 100) : 0 };
}

export interface CatalogFilter {
  keyword: string;
  status: CatalogStatus | "";
  /** 關鍵／重要／次要 */
  level: string;
  managedOnly: boolean;
}

export function visibleItems(
  nodes: TreeNode<CatalogItem>[],
  filter: CatalogFilter,
  isCollapsed: (item: CatalogItem) => boolean,
): TreeNode<CatalogItem>[] {
  const words = filter.keyword.toLowerCase().split(/\s+/).filter(Boolean);
  const filtering = words.length > 0 || filter.status !== "" || filter.level !== "" || filter.managedOnly;
  // While looking for something, everything found is shown.
  if (!filtering) return expandedNodes(nodes, isCollapsed);

  return withAncestors(nodes, (item) => {
    const text = [item.item_code, item.item_name, item.short_name, item.type_name, item.default_group, item.note]
      .join(" ")
      .toLowerCase();
    return (
      words.every((w) => text.includes(w)) &&
      (filter.status === "" || item.status === filter.status) &&
      (filter.level === "" || item.mgmt_level === filter.level) &&
      (!filter.managedOnly || item.manages_default)
    );
  });
}

export interface CatalogPage {
  label: string;
  to: string | null;
  problem: string | null;
}

/** Where an item's data is. Several links often lead to the same page. */
export function pagesOf(links: CatalogLink[], grids: GridListItem[]): CatalogPage[] {
  const pages = new Map<string, CatalogPage>();
  for (const link of links) {
    const { label, to } = tablePage(link.source_table, grids);
    const known = pages.get(label);
    if (!known) pages.set(label, { label, to, problem: link.problem });
    else known.problem ??= link.problem;
  }
  return [...pages.values()];
}
