import { ElMessage, ElMessageBox } from "element-plus";
import { computed, type Ref, ref } from "vue";

import type { GridFieldSchema } from "@/types/api";
import { cellText, type GridRow, isInactive, type RowFilter } from "@/utils/gridRows";
import {
  CODE,
  followNewCode,
  gridTree,
  isTreeGrid,
  NAME,
  newTreeRow,
  placeProblem,
  type TreePlace,
  visibleTree,
} from "@/utils/gridTree";
import { itemsAbove, itemsBelow } from "@/utils/tree";

/**
 * What the generic table can do on top of the usual when its rows form a tree
 * (性質項目維護). For any other table `isTree` is false and none of this shows.
 */
export function useGridTree(fields: Ref<GridFieldSchema[]>, rows: Ref<GridRow[]>, filter: Ref<RowFilter>) {
  const isTree = computed(() => isTreeGrid(fields.value));
  // By code: after a save every row is a new object.
  const collapsed = ref(new Set<string>());

  const nodes = computed(() => (isTree.value ? gridTree(rows.value) : []));
  const nodeOf = computed(() => new Map(nodes.value.map((n) => [n.item.uid, n])));

  const codeOf = (row: GridRow): string => cellText(row.values[CODE]);
  const isCollapsed = (row: GridRow): boolean => collapsed.value.has(codeOf(row));

  function shown(): GridRow[] {
    return visibleTree(fields.value, nodes.value, filter.value, isCollapsed).map((n) => n.item);
  }

  function toggle(row: GridRow): void {
    const code = codeOf(row);
    if (!collapsed.value.delete(code)) collapsed.value.add(code);
  }

  function collapseAll(): void {
    collapsed.value = new Set(nodes.value.filter((n) => n.hasChildren).map((n) => codeOf(n.item)));
  }

  function expandAll(): void {
    collapsed.value = new Set();
  }

  /** The new row, or null when nothing can be added there. */
  function add(from: GridRow, place: TreePlace): GridRow | null {
    const problem = placeProblem(fields.value, from, place);
    if (problem) {
      ElMessage.warning(problem);
      return null;
    }
    const row = newTreeRow(fields.value, rows.value, from, place);
    rows.value.push(row);
    if (place === "child") collapsed.value.delete(codeOf(from));
    return row;
  }

  /** A new row goes together with the new ones below it. */
  function removeNew(row: GridRow): void {
    const gone = new Set([row, ...itemsBelow(nodes.value, row)]);
    rows.value = rows.value.filter((r) => !gone.has(r));
    if (gone.size > 1) ElMessage.info(`連同底下新增的，一共移除 ${gone.size} 筆。`);
  }

  async function onEdited(row: GridRow, column: string): Promise<void> {
    if (!isTree.value) return;
    if (column === CODE) followNewCode(rows.value, row);
    if (column === "is_active") await switchTogether(row);
  }

  // The server refuses an item in use below one that isn't, so what has to
  // change along with this one is offered right away.
  async function switchTogether(row: GridRow): Promise<void> {
    const off = isInactive(row);
    const others = off
      ? itemsBelow(nodes.value, row).filter((r) => !isInactive(r))
      : itemsAbove(nodes.value, row).filter(isInactive);
    if (others.length === 0) return;

    const names = others.slice(0, 5).map((r) => `「${cellText(r.values[NAME]) || codeOf(r)}」`);
    const list = names.join("、") + (others.length > names.length ? "…" : "");
    const [question, action] = off
      ? [`底下還有 ${others.length} 個啟用中的項目：${list}。上層停用時，下層也要一起停用。`, "一起停用"]
      : [`上層${list}目前是停用狀態，也要一起啟用。`, "一起啟用"];
    try {
      await ElMessageBox.confirm(question, `${off ? "停用" : "啟用"}「${cellText(row.values[NAME])}」`, {
        type: "warning",
        confirmButtonText: action,
        cancelButtonText: "取消",
        autofocus: false,
      });
    } catch {
      row.values.is_active = off ? "啟用" : "停用";
      return;
    }
    for (const r of others) r.values.is_active = off ? "停用" : "啟用";
  }

  return { isTree, nodeOf, isCollapsed, shown, toggle, collapseAll, expandAll, add, removeNew, onEdited };
}
