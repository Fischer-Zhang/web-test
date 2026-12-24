import { describe, expect, it } from "vitest";

import type { ToleranceSegmentListItem } from "@/types/api";

import {
  applyMerge,
  applySplit,
  cellValue,
  describeDeletion,
  describeDeletions,
  describeToleranceChanges,
  isCellChanged,
  loadedSegment,
  newSegment,
  planToleranceSave,
  removeNewRow,
  restoreRow,
  setCellValue,
  type ToleranceFilter,
  type ToleranceRow,
  visibleTolerances,
} from "../toleranceRows";
import { planMerge, planSplit } from "../toleranceSplit";

const STATES = ["甲", "乙"];
let nextId = 0;

function item(code: string, size_gt: number, size_le: number, minus = 0.02): ToleranceSegmentListItem {
  return {
    id: ++nextId,
    code,
    shape: "圓形類",
    shape_param: "直徑",
    size_gt,
    size_le,
    version: 7,
    updated_by: "測試員",
    updated_at: "2026-01-02T03:04:05",
    values: [{ process_state: "甲", tol_minus: minus, tol_plus: 0 }],
  };
}

const three = (): ToleranceRow[] =>
  [item("RO-01", 0, 3), item("RO-02", 3, 6, 0.03), item("RO-03", 6, 10, 0.05)].map((i) => loadedSegment(i, STATES));

const byCode = (rows: ToleranceRow[], code: string): ToleranceRow => {
  const row = rows.find((r) => r.code === code);
  if (!row) throw new Error(`no row ${code}`);
  return row;
};

const ranges = (rows: ToleranceRow[]): string[] =>
  rows.filter((r) => !r.deleted).map((r) => `${r.code} ${r.size_gt}-${r.size_le}`);

/** Join two neighbours, keeping the first one named. */
function merge(rows: ToleranceRow[], keep: string, drop: string): void {
  const keeper = byCode(rows, keep);
  const live = rows.filter((r) => !r.deleted);
  const option = planMerge(live, keeper).find((o) => [o.lower.code, o.upper.code].includes(drop));
  if (!option) throw new Error(`${keep} and ${drop} don't touch`);
  applyMerge(option, keeper);
}

const NO_FILTER: ToleranceFilter = { group: "", keyword: "", sortColumn: null, sortOrder: null };

describe("cells", () => {
  it("are read and written by the names the backend uses", () => {
    const row = three()[0];
    expect(cellValue(row, "code")).toBe("RO-01");
    expect(cellValue(row, "甲.tol_minus")).toBe(0.02);
    expect(cellValue(row, "乙.tol_plus")).toBeNull();
    setCellValue(row, "乙.tol_plus", 0.1);
    setCellValue(row, "size_le", 4);
    expect(row.cells["乙"]).toEqual({ tol_minus: null, tol_plus: 0.1 });
    expect(row.size_le).toBe(4);
  });

  it("know whether they changed, and typing never touches what was loaded", () => {
    const row = three()[0];
    expect(isCellChanged(row, "甲.tol_minus")).toBe(false);
    setCellValue(row, "甲.tol_minus", 0.04);
    expect(isCellChanged(row, "甲.tol_minus")).toBe(true);
    expect(row.loaded?.cells["甲"].tol_minus).toBe(0.02);
    setCellValue(row, "甲.tol_minus", 0.02);
    expect(isCellChanged(row, "甲.tol_minus")).toBe(false);
  });

  it("a blank and a zero are different", () => {
    const row = three()[0];
    setCellValue(row, "甲.tol_plus", null);
    expect(isCellChanged(row, "甲.tol_plus")).toBe(true);
  });
});

describe("planToleranceSave", () => {
  it("sends nothing when nothing changed, and never an empty new row", () => {
    const rows = [...three(), newSegment(STATES)];
    expect(planToleranceSave(rows)).toEqual({ segments: [], uids: [], deleted: [] });
    expect(describeToleranceChanges(rows)).toBe("");
  });

  it("sends an edited segment whole, with the version it was loaded with", () => {
    const rows = three();
    setCellValue(rows[1], "甲.tol_plus", 0.01);
    const plan = planToleranceSave(rows);
    expect(plan.uids).toEqual([rows[1].uid]);
    expect(plan.segments).toEqual([
      {
        id: rows[1].id,
        version: 7,
        code: "RO-02",
        shape: "圓形類",
        shape_param: "直徑",
        size_gt: 3,
        size_le: 6,
        values: [{ process_state: "甲", tol_minus: 0.03, tol_plus: 0.01 }],
      },
    ]);
    expect(describeToleranceChanges(rows)).toBe("修改 1 段");
  });

  it("sends a blank size as blank, not as 0, and half a pair as half a pair", () => {
    const row = newSegment(STATES, { code: "RO-09" });
    setCellValue(row, "乙.tol_plus", 0.1);
    const [sent] = planToleranceSave([row]).segments;
    expect(sent.size_gt).toBeNull();
    expect(sent.values).toEqual([{ process_state: "乙", tol_minus: null, tol_plus: 0.1 }]);
  });

  it("sends a deletion under the stored code, even if the code was edited first", () => {
    const rows = three();
    rows[0].code = "XX";
    rows[0].deleted = true;
    expect(planToleranceSave(rows)).toEqual({
      segments: [],
      uids: [],
      deleted: [{ id: rows[0].id, version: 7, code: "RO-01" }],
    });
  });
});

describe("merging", () => {
  it("one segment takes over the sizes, the other one goes", () => {
    const rows = three();
    merge(rows, "RO-02", "RO-01");
    expect(ranges(rows)).toEqual(["RO-02 0-6", "RO-03 6-10"]);
    expect(byCode(rows, "RO-02").cells["甲"].tol_minus).toBe(0.03);
    expect(describeToleranceChanges(rows)).toBe("修改 1 段、刪除 1 段");
    const plan = planToleranceSave(rows);
    expect(plan.deleted.map((d) => d.code)).toEqual(["RO-01"]);
    expect(plan.segments.map((s) => [s.code, s.size_gt, s.size_le])).toEqual([["RO-02", 0, 6]]);
  });

  it("can be taken back", () => {
    const rows = three();
    merge(rows, "RO-01", "RO-02");
    expect(restoreRow(rows, byCode(rows, "RO-02"))).toEqual([]);
    expect(ranges(rows)).toEqual(["RO-01 0-3", "RO-02 3-6", "RO-03 6-10"]);
    expect(describeToleranceChanges(rows)).toBe("");
  });

  it("taking back the first of two merges takes back the second one as well", () => {
    const rows = three();
    merge(rows, "RO-01", "RO-02");
    merge(rows, "RO-01", "RO-03");
    expect(ranges(rows)).toEqual(["RO-01 0-10"]);
    restoreRow(rows, byCode(rows, "RO-02"));
    expect(ranges(rows)).toEqual(["RO-01 0-3", "RO-02 3-6", "RO-03 6-10"]);
  });

  it("taking back only the last one leaves the first", () => {
    const rows = three();
    merge(rows, "RO-01", "RO-02");
    merge(rows, "RO-01", "RO-03");
    restoreRow(rows, byCode(rows, "RO-03"));
    expect(ranges(rows)).toEqual(["RO-01 0-6", "RO-03 6-10"]);
  });

  it("works through a segment that was itself merged away afterwards", () => {
    const rows = three();
    merge(rows, "RO-02", "RO-01");
    merge(rows, "RO-03", "RO-02");
    expect(ranges(rows)).toEqual(["RO-03 0-10"]);
    restoreRow(rows, byCode(rows, "RO-01"));
    expect(ranges(rows)).toEqual(["RO-01 0-3", "RO-02 3-6", "RO-03 6-10"]);
  });

  it("does not overwrite a range that was edited since, and says so", () => {
    const rows = three();
    merge(rows, "RO-01", "RO-02");
    byCode(rows, "RO-01").size_le = 5;
    expect(restoreRow(rows, byCode(rows, "RO-02"))).toEqual(["RO-01"]);
    expect(ranges(rows)).toEqual(["RO-01 0-5", "RO-02 3-6", "RO-03 6-10"]);
  });

  it("a new row that was merged away is neither stored nor counted", () => {
    const rows = [...three(), newSegment(STATES, { code: "RO-04", shape: "圓形類", shape_param: "直徑", size_gt: 10, size_le: 12 })];
    merge(rows, "RO-03", "RO-04");
    expect(ranges(rows)).toEqual(["RO-01 0-3", "RO-02 3-6", "RO-03 6-12"]);
    expect(describeToleranceChanges(rows)).toBe("修改 1 段");
    expect(planToleranceSave(rows).deleted).toEqual([]);
  });
});

describe("removeNewRow", () => {
  function cut(rows: ToleranceRow[], code: string, at: number, newCode: string): ToleranceRow {
    const plan = planSplit(rows, "圓形類", "直徑", at);
    if (!plan.ok || plan.code !== code) throw new Error(`can't cut ${code} at ${at}`);
    return applySplit(rows, byCode(rows, code), plan, newCode);
  }

  it("a split-off segment gives its sizes back to the one it was cut from", () => {
    const rows = three();
    const upper = cut(rows, "RO-02", 4, "RO-04");
    expect(ranges(rows)).toEqual(["RO-01 0-3", "RO-02 3-4", "RO-04 4-6", "RO-03 6-10"]);
    expect(upper.cells).toEqual(byCode(rows, "RO-02").cells);
    const after = removeNewRow(rows, upper);
    expect(ranges(after)).toEqual(["RO-01 0-3", "RO-02 3-6", "RO-03 6-10"]);
    expect(describeToleranceChanges(after)).toBe("");
  });

  it("also when its own range was edited in the meantime", () => {
    const rows = three();
    const upper = cut(rows, "RO-02", 4, "RO-04");
    upper.size_gt = 5;
    upper.size_le = null;
    expect(ranges(removeNewRow(rows, upper))).toEqual(["RO-01 0-3", "RO-02 3-6", "RO-03 6-10"]);
  });

  it("only gives back what no later cut has taken", () => {
    const rows = three();
    const middle = cut(rows, "RO-03", 7, "RO-04");
    cut(rows, "RO-04", 8, "RO-05");
    expect(ranges(removeNewRow(rows, middle))).toEqual(["RO-01 0-3", "RO-02 3-6", "RO-03 6-8", "RO-05 8-10"]);
  });

  it("gives them to whichever segment ends at the cut now", () => {
    const rows = three();
    const upper = cut(rows, "RO-03", 8, "RO-04");
    cut(rows, "RO-03", 7, "RO-05");
    expect(ranges(removeNewRow(rows, upper))).toEqual(["RO-01 0-3", "RO-02 3-6", "RO-03 6-7", "RO-05 7-10"]);
  });

  it("brings back what had been merged into it first", () => {
    const rows = three();
    const upper = cut(rows, "RO-02", 4, "RO-04");
    merge(rows, "RO-04", "RO-03");
    expect(ranges(rows)).toEqual(["RO-01 0-3", "RO-02 3-4", "RO-04 4-10"]);
    expect(ranges(removeNewRow(rows, upper))).toEqual(["RO-01 0-3", "RO-02 3-6", "RO-03 6-10"]);
  });

  it("an ordinary new row just goes", () => {
    const extra = newSegment(STATES, { code: "RO-09", shape: "圓形類", shape_param: "直徑", size_gt: 3, size_le: 4 });
    const rows = [...three(), extra];
    expect(ranges(removeNewRow(rows, extra))).toEqual(["RO-01 0-3", "RO-02 3-6", "RO-03 6-10"]);
  });
});

describe("what a deletion means", () => {
  it("names the sizes that are left without a tolerance", () => {
    const rows = three();
    expect(describeDeletion(rows, rows[1])).toBe("圓形類／直徑 的 3 < 尺寸 ≤ 6 就沒有公差了。");
    rows[1].deleted = true;
    expect(describeDeletions(rows)).toEqual(["RO-02（圓形類／直徑，3 < 尺寸 ≤ 6）：刪除後 3 < 尺寸 ≤ 6 沒有公差"]);
  });

  it("only the part that nothing else covers", () => {
    const rows = three();
    rows[1].deleted = true;
    rows[2].size_gt = 4;
    expect(describeDeletions(rows)[0]).toContain("刪除後 3 < 尺寸 ≤ 4 沒有公差");
    rows[2].size_gt = 3;
    expect(describeDeletions(rows)[0]).toContain("其他段已涵蓋");
  });

  it("a merge leaves nothing uncovered and says where the sizes went", () => {
    const rows = three();
    merge(rows, "RO-01", "RO-02");
    expect(describeDeletions(rows)).toEqual(["RO-02（圓形類／直徑，3 < 尺寸 ≤ 6）：併入 RO-01"]);
  });

  it("goes by the stored range, not by one typed just before", () => {
    const rows = three();
    rows[1].size_le = 4;
    rows[1].deleted = true;
    expect(describeDeletions(rows)[0]).toContain("3 < 尺寸 ≤ 6 沒有公差");
  });
});

describe("visibleTolerances", () => {
  const shown = (rows: ToleranceRow[], filter: Partial<ToleranceFilter>): string[] =>
    visibleTolerances(rows, { ...NO_FILTER, ...filter }).map((r) => r.code);

  it("filters by group and by keyword; a number finds the range it falls into", () => {
    const rows = [...three(), loadedSegment({ ...item("HX-01", 2, 9), shape: "六角類", shape_param: "對邊" }, STATES)];
    expect(shown(rows, { group: "六角類／對邊" })).toEqual(["HX-01"]);
    expect(shown(rows, { keyword: "ro-02" })).toEqual(["RO-02"]);
    expect(shown(rows, { keyword: "3" })).toEqual(["RO-01", "RO-03", "HX-01"]);
    expect(shown(rows, { keyword: "圓形 7.5" })).toEqual(["RO-03"]);
  });

  it("always shows what the next save would touch", () => {
    const rows = [...three(), newSegment(STATES)];
    rows[0].deleted = true;
    setCellValue(rows[1], "甲.tol_plus", 1);
    expect(shown(rows, { keyword: "沒有這種東西" })).toEqual(["RO-01", "RO-02", ""]);
  });

  it("sorts by what was loaded, with new rows last", () => {
    const rows = [newSegment(STATES, { code: "RO-00" }), ...three()];
    rows[1].size_gt = 99;
    expect(shown(rows, { sortColumn: "size_gt", sortOrder: "descending" })).toEqual(["RO-03", "RO-02", "RO-01", "RO-00"]);
  });
});
