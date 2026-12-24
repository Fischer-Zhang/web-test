import { computed, type ComputedRef, markRaw } from "vue";

export interface TableRow<T> {
  uid: number;
  row: T;
}

/**
 * Rows for an <el-table> whose cells can be edited. el-table watches its data
 * deeply, so handing it the rows themselves makes every character typed into
 * one of them redraw the whole table -- 140 ms per key on the longest one. It
 * gets a sealed envelope per row instead, which that watch doesn't look into;
 * the cells take the row out and follow it on their own.
 */
export function useTableRows<T extends { uid: number }>(rows: () => T[]): ComputedRef<TableRow<T>[]> {
  const envelopes = new WeakMap<T, TableRow<T>>();

  function envelope(row: T): TableRow<T> {
    let known = envelopes.get(row);
    if (!known) {
      known = markRaw({ uid: row.uid, row });
      envelopes.set(row, known);
    }
    return known;
  }

  // Same rows, same array: recomputing the filter must not redraw either.
  return computed((previous) => {
    const next = rows().map(envelope);
    const same = previous?.length === next.length && next.every((item, i) => item === previous[i]);
    return same ? previous : next;
  });
}
