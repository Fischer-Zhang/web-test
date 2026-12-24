import { describe, expect, it } from "vitest";

import {
  codeProblem,
  describeRange,
  formatSize,
  listGroups,
  planMerge,
  planSplit,
  suggestCode,
  type SplitFailure,
  type SplitPlan,
  type SplitRow,
  uncoveredSizes,
} from "../toleranceSplit";

function row(code: string, size_gt: number | null, size_le: number | null, shape = "圓形類", shape_param = "直徑"): SplitRow {
  return { code, shape, shape_param, size_gt, size_le };
}

// The example from the feature request: (0, 3] and (3, 6].
const EXAMPLE = [row("RO-01", 0, 3), row("RO-02", 3, 6)];

function ok(result: SplitPlan | SplitFailure): SplitPlan {
  if (!result.ok) throw new Error(`expected a plan, got ${result.reason}: ${result.message}`);
  return result;
}

function failure(result: SplitPlan | SplitFailure): SplitFailure {
  if (result.ok) throw new Error("expected a failure, got a plan");
  return result;
}

describe("planSplit", () => {
  it("cuts the containing segment in two, exactly as in the request (0,3] + (3,6] at 1.5)", () => {
    const plan = ok(planSplit(EXAMPLE, "圓形類", "直徑", 1.5));
    expect(plan.index).toBe(0);
    expect(plan.code).toBe("RO-01");
    expect(plan.at).toBe(1.5);
    expect(plan.original).toEqual({ size_gt: 0, size_le: 3 });
    expect(plan.lower).toEqual({ size_gt: 0, size_le: 1.5 });
    expect(plan.upper).toEqual({ size_gt: 1.5, size_le: 3 });
  });

  it("can cut a later segment and reports its position", () => {
    const plan = ok(planSplit(EXAMPLE, "圓形類", "直徑", 4.5));
    expect(plan.index).toBe(1);
    expect(plan.lower).toEqual({ size_gt: 3, size_le: 4.5 });
    expect(plan.upper).toEqual({ size_gt: 4.5, size_le: 6 });
  });

  it("returns whole hundredths, not float noise", () => {
    const plan = ok(planSplit([row("A", 0, 3)], "圓形類", "直徑", 1.15));
    expect(plan.at).toBe(1.15);
    expect(plan.lower.size_le).toBe(1.15);
    expect(plan.upper.size_gt).toBe(1.15);
  });

  it("only looks at the chosen (shape, param) group", () => {
    const rows = [row("RO-01", 0, 3), row("HX-01", 0, 10, "六角類", "對邊"), row("HX-02", 10, 20, "六角類", "對邊")];
    const plan = ok(planSplit(rows, "六角類", "對邊", 5));
    expect(plan.index).toBe(1);
    expect(plan.code).toBe("HX-01");
    expect(planSplit(rows, "圓形類", "直徑", 5).ok).toBe(false);
  });

  it("ignores rows whose range isn't filled in yet", () => {
    const rows = [row("", null, null), row("RO-01", 0, 3), row("RO-02", 3, null)];
    expect(ok(planSplit(rows, "圓形類", "直徑", 1.5)).index).toBe(1);
  });

  it("works on unsaved rows too (it never needs an id)", () => {
    const plan = ok(planSplit([row("NEW-1", 10, 20)], "圓形類", "直徑", 15));
    expect(plan.lower).toEqual({ size_gt: 10, size_le: 15 });
  });

  describe("refuses", () => {
    it("no number / NaN", () => {
      expect(failure(planSplit(EXAMPLE, "圓形類", "直徑", null)).reason).toBe("no-number");
      expect(failure(planSplit(EXAMPLE, "圓形類", "直徑", Number.NaN)).reason).toBe("no-number");
    });

    it("more than 2 decimals (the columns are DECIMAL(7,2))", () => {
      expect(failure(planSplit(EXAMPLE, "圓形類", "直徑", 1.555)).reason).toBe("too-many-decimals");
    });

    it("a point that already is a boundary, naming the segments that own it", () => {
      const mid = failure(planSplit(EXAMPLE, "圓形類", "直徑", 3));
      expect(mid.reason).toBe("at-boundary");
      expect(mid.message).toContain("RO-01");
      expect(mid.message).toContain("RO-02");
      expect(failure(planSplit(EXAMPLE, "圓形類", "直徑", 0)).reason).toBe("at-boundary");
      expect(failure(planSplit(EXAMPLE, "圓形類", "直徑", 6)).reason).toBe("at-boundary");
    });

    it("a point outside everything the group covers", () => {
      const above = failure(planSplit(EXAMPLE, "圓形類", "直徑", 7));
      expect(above.reason).toBe("out-of-range");
      expect(above.message).toContain("0–6");
      expect(failure(planSplit(EXAMPLE, "圓形類", "直徑", -1)).reason).toBe("out-of-range");
    });

    it("a point inside a gap between two segments", () => {
      const gappy = [row("A", 0, 3), row("B", 5, 6)];
      expect(failure(planSplit(gappy, "圓形類", "直徑", 4)).reason).toBe("in-gap");
    });

    it("a point that two overlapping segments both contain (the data is already inconsistent)", () => {
      const overlapping = [row("A", 0, 3), row("B", 1, 4)];
      const result = failure(planSplit(overlapping, "圓形類", "直徑", 2));
      expect(result.reason).toBe("overlap");
      expect(result.message).toContain("A");
      expect(result.message).toContain("B");
    });

    it("a group with no usable segment", () => {
      expect(failure(planSplit(EXAMPLE, "六角類", "對邊", 1.5)).reason).toBe("no-group");
      expect(failure(planSplit([], "圓形類", "直徑", 1.5)).reason).toBe("no-group");
    });
  });

  it("does not modify the rows it is given", () => {
    const rows = [row("RO-01", 0, 3), row("RO-02", 3, 6)];
    const before = JSON.stringify(rows);
    planSplit(rows, "圓形類", "直徑", 1.5);
    expect(JSON.stringify(rows)).toBe(before);
  });
});

describe("listGroups", () => {
  it("lists each (shape, param) once, in first-seen order, skipping blanks", () => {
    const rows = [
      row("a", 0, 1),
      row("b", 1, 2, "六角類", "對邊"),
      row("c", 2, 3),
      row("d", 0, 1, "", "直徑"),
      row("e", 0, 1, "方形類", "  "),
    ];
    expect(listGroups(rows)).toEqual([
      { shape: "圓形類", shape_param: "直徑" },
      { shape: "六角類", shape_param: "對邊" },
    ]);
  });
});

describe("suggestCode", () => {
  it("continues the group's own numbering (RO-01, RO-02 -> RO-03)", () => {
    expect(suggestCode(EXAMPLE, "圓形類", "直徑")).toBe("RO-03");
  });

  it("goes after the highest number in use, even if it isn't the last in size order", () => {
    const rows = [row("RO-05", 0, 3), row("RO-02", 3, 6)];
    expect(suggestCode(rows, "圓形類", "直徑")).toBe("RO-06");
  });

  it("keeps the zero padding the group uses", () => {
    expect(suggestCode([row("RO-009", 0, 3)], "圓形類", "直徑")).toBe("RO-010");
    expect(suggestCode([row("RO-9", 0, 3)], "圓形類", "直徑")).toBe("RO-10");
  });

  it("counts codes from other groups too, because codes are unique across all of them", () => {
    const rows = [row("RO-01", 0, 3), row("RO-07", 0, 5, "六角類", "對邊")];
    expect(suggestCode(rows, "圓形類", "直徑")).toBe("RO-08");
  });

  it("uses the group's most common prefix", () => {
    const rows = [row("RO-01", 0, 3), row("TEST-RO-01", 3, 6), row("TEST-RO-02", 6, 9)];
    expect(suggestCode(rows, "圓形類", "直徑")).toBe("TEST-RO-03");
  });

  it("gives up (empty string) when there is no numbered code to copy", () => {
    expect(suggestCode([row("ROUND", 0, 3)], "圓形類", "直徑")).toBe("");
    expect(suggestCode([], "圓形類", "直徑")).toBe("");
  });
});

describe("codeProblem", () => {
  it("accepts a fresh code", () => {
    expect(codeProblem("RO-03", EXAMPLE)).toBeNull();
  });

  it("rejects blank, over-long and already-used codes (case-insensitively)", () => {
    expect(codeProblem("   ", EXAMPLE)).toContain("代碼");
    expect(codeProblem("X".repeat(17), EXAMPLE)).toContain("16");
    expect(codeProblem("RO-01", EXAMPLE)).toContain("已經存在");
    expect(codeProblem("ro-01", EXAMPLE)).toContain("已經存在");
    expect(codeProblem("X".repeat(16), EXAMPLE)).toBeNull();
  });
});

describe("planMerge", () => {
  const rows = [row("RO-01", 0, 3), row("RO-02", 3, 6), row("RO-03", 6, 10), row("HX-01", 6, 9, "六角類", "對邊")];

  it("offers the segment right below and the one right above", () => {
    const options = planMerge(rows, rows[1]);
    expect(options.map((o) => [o.lower.code, o.upper.code])).toEqual([
      ["RO-01", "RO-02"],
      ["RO-02", "RO-03"],
    ]);
    expect(options.map((o) => o.range)).toEqual([
      { size_gt: 0, size_le: 6 },
      { size_gt: 3, size_le: 10 },
    ]);
  });

  it("offers only what there is, whatever order the rows are in", () => {
    const shuffled = [rows[2], rows[3], rows[0], rows[1]];
    expect(planMerge(shuffled, rows[0]).map((o) => o.upper.code)).toEqual(["RO-02"]);
    expect(planMerge(shuffled, rows[3])).toEqual([]);
  });

  it("never joins across a gap, or a segment whose range isn't filled in", () => {
    const gappy = [row("A", 0, 3), row("B", 3.01, 6), row("C", 6, null)];
    expect(planMerge(gappy, gappy[0])).toEqual([]);
    expect(planMerge(gappy, gappy[1])).toEqual([]);
    expect(planMerge(gappy, gappy[2])).toEqual([]);
  });

  it("compares in whole hundredths", () => {
    const noisy = [row("A", 0, 0.1 + 0.2), row("B", 0.3, 1)];
    expect(planMerge(noisy, noisy[1])).toHaveLength(1);
  });
});

describe("uncoveredSizes", () => {
  it("is the whole range when nothing else covers it", () => {
    expect(uncoveredSizes({ size_gt: 3, size_le: 6 }, [row("A", 0, 3), row("B", 6, 9)])).toEqual([
      { size_gt: 3, size_le: 6 },
    ]);
  });

  it("is only the parts left over, smallest first", () => {
    const others = [row("C", 5, 5.5), row("A", 0, 3.5), row("B", 4, 4.5)];
    expect(uncoveredSizes({ size_gt: 3, size_le: 6 }, others)).toEqual([
      { size_gt: 3.5, size_le: 4 },
      { size_gt: 4.5, size_le: 5 },
      { size_gt: 5.5, size_le: 6 },
    ]);
  });

  it("is nothing when other segments cover it, together or alone", () => {
    expect(uncoveredSizes({ size_gt: 3, size_le: 6 }, [row("A", 0, 9)])).toEqual([]);
    expect(uncoveredSizes({ size_gt: 3, size_le: 6 }, [row("A", 4, 6), row("B", 3, 4)])).toEqual([]);
  });

  it("ignores rows without a usable range", () => {
    expect(uncoveredSizes({ size_gt: 3, size_le: 6 }, [row("A", null, 9), row("B", 9, 1)])).toHaveLength(1);
  });
});

describe("formatting", () => {
  it("drops pointless trailing zeros", () => {
    expect(formatSize(1.5)).toBe("1.5");
    expect(formatSize(3)).toBe("3");
    expect(formatSize(0)).toBe("0");
    expect(formatSize(1.15)).toBe("1.15");
  });

  it("describes a range the way the 總覽 page does", () => {
    expect(describeRange({ size_gt: 0, size_le: 1.5 })).toBe("0 < 尺寸 ≤ 1.5");
  });
});
