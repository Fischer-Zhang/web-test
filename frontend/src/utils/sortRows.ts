// Sorting shared by the tables that can be edited.

export type SortOrder = "ascending" | "descending" | null;

/**
 * Sort by what the server sent, never by what is being typed: a row must not
 * jump away while someone is working on it. Rows that are not in the database
 * yet stay at the end, where they were added, and blanks come last either way
 * -- they are never what one sorts to find.
 */
export function sortRows<T extends { loaded: unknown }>(
  rows: T[],
  order: SortOrder,
  valueOf: (row: T) => unknown,
  numeric: boolean,
): T[] {
  if (!order) return rows;
  const direction = order === "descending" ? -1 : 1;
  const textOf = (row: T): string => String(valueOf(row) ?? "").trim();

  const compare = (a: T, b: T): number => {
    const [x, y] = [textOf(a), textOf(b)];
    if (x === "" || y === "") return Number(x === "") - Number(y === "");
    const [m, n] = [Number(x), Number(y)];
    const difference =
      numeric && !Number.isNaN(m) && !Number.isNaN(n) ? m - n : x.localeCompare(y, "zh-TW", { numeric: true });
    return direction * difference;
  };
  return [...rows.filter((r) => r.loaded !== null).sort(compare), ...rows.filter((r) => r.loaded === null)];
}
