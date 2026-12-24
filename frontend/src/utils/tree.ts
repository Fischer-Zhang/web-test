// Lists whose entries name their parent (性質項目), shown as an indented tree:
// 管理項目 and the 性質項目維護 table both use this.

export interface TreeNode<T> {
  item: T;
  /** 1 for the top level. */
  depth: number;
  hasChildren: boolean;
}

/**
 * Every item, each one followed by what is below it; siblings keep the order
 * they come in. Nothing gets lost: an item whose parent isn't in the list
 * goes to the top level, and so does the first of a ring of items that are
 * each other's parents.
 */
export function treeOf<T, K>(items: T[], keyOf: (item: T) => K, parentOf: (item: T) => K | null): TreeNode<T>[] {
  const known = new Set(items.map(keyOf));
  const children = new Map<K, T[]>();
  const top: T[] = [];
  for (const item of items) {
    const parent = parentOf(item);
    if (parent === null || !known.has(parent)) top.push(item);
    else if (children.has(parent)) children.get(parent)?.push(item);
    else children.set(parent, [item]);
  }

  const nodes: TreeNode<T>[] = [];
  const placed = new Set<K>();
  function place(item: T, depth: number): void {
    const key = keyOf(item);
    if (placed.has(key)) return;
    placed.add(key);
    const below = children.get(key) ?? [];
    nodes.push({ item, depth, hasChildren: below.length > 0 });
    for (const child of below) place(child, depth + 1);
  }
  for (const item of [...top, ...items]) place(item, 1);
  return nodes;
}

/** Without what is below a collapsed item. */
export function expandedNodes<T>(nodes: TreeNode<T>[], isCollapsed: (item: T) => boolean): TreeNode<T>[] {
  let hiddenBelow = Infinity;
  return nodes.filter((node) => {
    if (node.depth > hiddenBelow) return false;
    hiddenBelow = node.hasChildren && isCollapsed(node.item) ? node.depth : Infinity;
    return true;
  });
}

/** The matching items plus everything above them, so that one still sees
 * where they belong. */
export function withAncestors<T>(nodes: TreeNode<T>[], matches: (item: T) => boolean): TreeNode<T>[] {
  // From the end: the parent of a node is the nearest one before it that is
  // one level up.
  const kept: TreeNode<T>[] = [];
  let parentDepth = 0;
  for (const node of [...nodes].reverse()) {
    if (node.depth !== parentDepth && !matches(node.item)) continue;
    kept.push(node);
    parentDepth = node.depth - 1;
  }
  return kept.reverse();
}

/** Everything below an item, however deep. */
export function itemsBelow<T>(nodes: TreeNode<T>[], item: T): T[] {
  const start = nodes.findIndex((n) => n.item === item);
  if (start < 0) return [];
  const rest = nodes.slice(start + 1);
  const end = rest.findIndex((n) => n.depth <= nodes[start].depth);
  return (end < 0 ? rest : rest.slice(0, end)).map((n) => n.item);
}

/** Its parent, the parent of that, and so on up to the top level. */
export function itemsAbove<T>(nodes: TreeNode<T>[], item: T): T[] {
  const start = nodes.findIndex((n) => n.item === item);
  if (start < 0) return [];
  const above: T[] = [];
  let depth = nodes[start].depth;
  for (const node of nodes.slice(0, start).reverse()) {
    if (node.depth >= depth) continue;
    above.push(node.item);
    depth = node.depth;
  }
  return above;
}
