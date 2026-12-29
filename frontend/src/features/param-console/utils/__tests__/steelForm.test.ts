import { describe, expect, it } from "vitest";

import type { SteelGradeDetail } from "../../types";
import { cellProblem } from "../cellProblems";
import {
  blankForm,
  compositionText,
  describeGradeChanges,
  describeGradeDeletions,
  fieldText,
  formOf,
  type GradeForm,
  gradeProblems,
  isFieldChanged,
  newComposition,
  planGradeSave,
  rangeText,
} from "../steelForm";

const DETAIL: SteelGradeDetail = {
  id: 5,
  code: null,
  standard: "虛構規格",
  category: "虛構類別",
  subcategory: null,
  name: "TEST-1",
  short_name: "T1",
  status: "使用中",
  updated_by: "測試員",
  updated_at: "2026-01-02T03:04:05",
  other_elements: null,
  characteristics: null,
  remarks: null,
  created_by: "測試員",
  created_at: "2026-01-02T03:04:05",
  version: 3,
  compositions: [
    { element: "C", min_pct: 0.06, max_pct: 0.08, raw_text: "0.06~0.08" },
    { element: "Mn", min_pct: null, max_pct: 0.5, raw_text: "0.50 max" },
  ],
  annealing: {
    ac1_temp: null,
    anneal_type: "球化",
    hold_temp: 700,
    hold_hours: 4,
    heat_rate: 100,
    cool_rate: 20,
    cool_to_temp: 600,
    heat_treat_hardness_min: null,
    heat_treat_hardness_max: 80,
    heat_treat_hardness_unit: "HRB",
    forming_hardness_min: 12,
    forming_hardness_max: 22,
    forming_hardness_unit: "HRC",
    heat_hours: 7,
    cool_hours: 5,
    heat_treat_hardness_center: null,
  },
};

function edited(change: (form: GradeForm) => void): { form: GradeForm; loaded: GradeForm } {
  const loaded = formOf(DETAIL);
  const form = structuredClone(loaded);
  change(form);
  return { form, loaded };
}

const changesAfter = (change: (form: GradeForm) => void): string => {
  const { form, loaded } = edited(change);
  return describeGradeChanges(form, loaded);
};

describe("rangeText", () => {
  it("writes ranges the way the backend does", () => {
    expect(rangeText(0.06, 0.08)).toBe("0.06-0.08");
    expect(rangeText(0.5, 0.5)).toBe("0.5");
    expect(rangeText(null, 0.03)).toBe("≤0.03");
    expect(rangeText(0.2, null)).toBe("≥0.2");
    expect(rangeText(null, null)).toBe("");
  });
});

describe("compositionText", () => {
  it("keeps the stored wording until the numbers are edited, and gets it back when they are put back", () => {
    const [carbon] = formOf(DETAIL).compositions;
    expect(compositionText(carbon)).toBe("0.06~0.08");
    carbon.max_pct = 0.09;
    expect(compositionText(carbon)).toBe("0.06-0.09");
    carbon.max_pct = 0.08;
    expect(compositionText(carbon)).toBe("0.06~0.08");
  });

  it("does not carry one element's wording over to another", () => {
    const carbon = formOf(DETAIL).compositions[0];
    carbon.element = "Si";
    expect(compositionText(carbon)).toBe("0.06-0.08");
  });
});

describe("describeGradeChanges", () => {
  it("is empty for an untouched form, stored or new", () => {
    expect(changesAfter(() => {})).toBe("");
    expect(describeGradeChanges(blankForm(), null)).toBe("");
  });

  it("counts every field, element and annealing value", () => {
    expect(changesAfter((f) => (f.basic.code = "X"))).toBe("修改 1 處");
    expect(changesAfter((f) => (f.compositions[0].max_pct = 1))).toBe("修改 1 處");
    expect(changesAfter((f) => f.compositions.splice(1, 1))).toBe("修改 1 處");
    expect(
      changesAfter((f) => {
        f.compositions.push({ ...newComposition(), element: "P", max_pct: 0.03 });
        f.annealing.hold_temp = 710;
        f.annealing.heat_treat_hardness_min = 60;
        f.annealing.forming_hardness_unit = "HRB";
      }),
    ).toBe("修改 4 處");
  });

  it("ignores stray spaces and blank rows", () => {
    expect(changesAfter((f) => (f.basic.name = " TEST-1 "))).toBe("");
    expect(changesAfter((f) => f.compositions.push(newComposition()))).toBe("");
  });

  it("unticking the annealing conditions is one change, whatever they held", () => {
    expect(
      changesAfter((f) => {
        f.annealing.hold_temp = 1;
        f.hasAnnealing = false;
      }),
    ).toBe("修改 1 處");
  });

  it("a new grade counts from the first thing typed", () => {
    const form = blankForm();
    form.basic.name = "TEST-2";
    expect(describeGradeChanges(form, null)).toBe("新鋼種");
  });
});

describe("describeGradeDeletions", () => {
  it("lists what a save would remove", () => {
    const { form, loaded } = edited((f) => {
      f.compositions.shift();
      f.hasAnnealing = false;
    });
    expect(describeGradeDeletions(form, loaded)).toEqual(["化學成分 C（0.06~0.08）", "整組標準退火條件"]);
  });

  it("is empty for edits and additions", () => {
    const { form, loaded } = edited((f) => (f.compositions[0].min_pct = 0.05));
    expect(describeGradeDeletions(form, loaded)).toEqual([]);
    expect(describeGradeDeletions(blankForm(), null)).toEqual([]);
  });
});

describe("planGradeSave", () => {
  it("sends back an untouched grade exactly as it was loaded", () => {
    const { payload } = planGradeSave(formOf(DETAIL), DETAIL.version);
    expect(payload.version).toBe(3);
    expect(payload.code).toBeNull();
    expect(payload.compositions).toEqual(DETAIL.compositions);
    expect(payload.annealing).toEqual({
      ac1_temp: null,
      anneal_type: "球化",
      hold_temp: 700,
      hold_hours: 4,
      heat_rate: 100,
      cool_rate: 20,
      cool_to_temp: 600,
      heat_treat_hardness_min: null,
      heat_treat_hardness_max: 80,
      heat_treat_hardness_unit: "HRB",
      forming_hardness_min: 12,
      forming_hardness_max: 22,
      forming_hardness_unit: "HRC",
    });
  });

  it("sends a blank number as blank, never as 0", () => {
    const form = blankForm();
    form.hasAnnealing = true;
    form.annealing.forming_hardness_unit = ""; // what a cleared box holds
    expect(planGradeSave(form, null).payload.annealing?.hold_temp).toBeNull();
    expect(planGradeSave(form, null).payload.annealing?.forming_hardness_unit).toBeNull();
    expect(planGradeSave(form, null).payload.compositions).toEqual([]);
  });
});

describe("gradeProblems", () => {
  it("finds the right element row although blank ones were not sent", () => {
    const form = blankForm();
    form.compositions.push({ ...newComposition(), element: "C", min_pct: 2, max_pct: 1 });
    const { compositionUids } = planGradeSave(form, null);
    const issue = { row: 0, columns: ["compositions.0.min_pct"], message: "下限不可大於上限" };
    const problems = gradeProblems([issue], form, compositionUids);
    const path = `compositions.${form.compositions[1].uid}.min_pct`;
    expect(cellProblem(problems, 0, path, fieldText(form, path))).toBe("下限不可大於上限");
    form.compositions[1].min_pct = 1;
    expect(cellProblem(problems, 0, path, fieldText(form, path))).toBe("");
  });
});

describe("isFieldChanged", () => {
  it("compares box by box", () => {
    const { form, loaded } = edited((f) => (f.annealing.hold_hours = 5));
    expect(isFieldChanged(form, loaded, "annealing.hold_hours")).toBe(true);
    expect(isFieldChanged(form, loaded, "annealing.hold_temp")).toBe(false);
    expect(isFieldChanged(form, null, "annealing.hold_hours")).toBe(false);
  });
});
