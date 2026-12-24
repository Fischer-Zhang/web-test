// Which cells the last save complained about, so that an editor can mark them
// instead of leaving the user to look for "the 3rd new row" in a long table.

import type { SaveIssue } from "@/types/api";

interface Marked {
  message: string;
  value: string;
}

export type CellProblems = Map<string, Marked>;

const keyOf = (uid: number, column: string): string => `${uid}|${column}`;

/**
 * `uids[i]` is the row that was sent as number i; `valueOf` the value a cell
 * holds now.
 */
export function collectCellProblems(
  issues: SaveIssue[],
  uids: number[],
  valueOf: (uid: number, column: string) => unknown,
): CellProblems {
  const problems: CellProblems = new Map();
  for (const issue of issues) {
    const uid = uids[issue.row];
    if (uid === undefined) continue;
    for (const column of issue.columns) {
      const key = keyOf(uid, column);
      // The first complaint about a cell is the one to fix first.
      if (!problems.has(key)) {
        problems.set(key, { message: issue.message, value: String(valueOf(uid, column) ?? "") });
      }
    }
  }
  return problems;
}

/** The complaint about a cell, for as long as it holds the value complained
 * about: once it is edited, only the next save can tell. */
export function cellProblem(problems: CellProblems, uid: number, column: string, value: unknown): string {
  const marked = problems.get(keyOf(uid, column));
  return marked && marked.value === String(value ?? "") ? marked.message : "";
}

/** What hovering over a cell says: the complaint about it, or what it was
 * before the edit that isn't saved yet. */
export function cellHint(problem: string | undefined, changed: boolean, before: string): string | undefined {
  if (problem) return problem;
  return changed ? `原本是：${before || "（空白）"}` : undefined;
}
