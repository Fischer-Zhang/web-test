import { describe, expect, it } from "vitest";

import {
  annealingValues,
  canBeAsked,
  nothingFound,
  plainText,
  type Question,
  questionParams,
  questionProblem,
  shown,
  sizeBoxes,
  sizeHint,
  tableGaps,
} from "../defaultLookup";
import { toleranceText } from "../toleranceRows";

const asked = (values: Partial<Question>): Question => ({
  shape: "",
  size: "",
  width: "",
  height: "",
  diagonal: "",
  steel: "",
  customer: "",
  pass: "",
  ...values,
});

describe("what is asked", () => {
  it.each(["12", "0.5", " 12.50 ", "１２．５"])("takes %s for a size", (size) => {
    expect(questionProblem(asked({ size }))).toBe("");
  });

  it.each(["0", "-3", "12mm", "1e999", "3-6"])("doesn't take %s for one", (size) => {
    expect(questionProblem(asked({ size }))).toContain("尺寸");
  });

  it("wants a whole number of passes", () => {
    expect(questionProblem(asked({ pass: "2" }))).toBe("");
    for (const pass of ["0", "1.5", "二"]) expect(questionProblem(asked({ pass }))).toContain("退次");
  });

  it("sends full-width digits as ordinary ones, and leaves out what is blank", () => {
    expect(plainText(" １２．５ ")).toBe("12.5");
    expect(questionParams(asked({ size: "12.5", steel: "S10X" }))).toEqual({ size: "12.5", steel_grade: "S10X" });
  });

  it("asks for each thing measured on the shape", () => {
    const measured = { 圓形類: ["直徑"], 偶正形類: ["對角", "對邊"], 長方形類: ["寬", "對角", "高"], 異形類: ["寬", "高"] };
    const labels = (shape: string, question = asked({})): string[] =>
      sizeBoxes(measured, shape, question).map((b) => b.label);
    expect(labels("")).toEqual(["尺寸"]);
    expect(labels("圓形類")).toEqual(["直徑"]);
    expect(labels("偶正形類")).toEqual(["對邊", "對角"]);
    expect(labels("長方形類")).toEqual(["寬", "高", "對角"]);
    expect(labels("異形類")).toEqual(["寬", "高"]);
    // Nothing is known about it, or not yet.
    expect(labels("奇正形類")).toEqual(["尺寸"]);
    // From an address: it narrows the answer down, so it has to show.
    expect(labels("長方形類", asked({ size: "10" }))).toEqual(["尺寸", "寬", "高", "對角"]);
  });

  it("says which sizes are not looked up by width and height", () => {
    expect(sizeHint([{ name: "width", label: "寬" }, { name: "height", label: "高" }])).toContain("R角用「高」查");
    expect(sizeHint([{ name: "size", label: "對邊" }, { name: "diagonal", label: "對角" }])).toBe("");
  });

  it("names the size that is wrong, and one of them will do", () => {
    expect(questionProblem(asked({ width: "30", height: "x" }))).toBe("高請填大於 0 的數字");
    expect(canBeAsked(asked({ height: "10" }))).toBe(true);
    expect(questionParams(asked({ width: "30", diagonal: "32" }))).toEqual({ width: "30", diagonal: "32" });
  });

  it("needs more than a shape", () => {
    expect(canBeAsked(asked({ shape: "圓形類", pass: "1" }))).toBe(false);
    expect(canBeAsked(asked({ size: "12" }))).toBe(true);
    expect(canBeAsked(asked({ customer: "虛構客戶" }))).toBe(true);
    expect(canBeAsked(asked({ customer: "虛構客戶", size: "abc" }))).toBe(false);
  });
});

describe("what is answered", () => {
  it("says why there is nothing", () => {
    expect(nothingFound()).toBe("沒有符合的設定");
    expect(nothingFound({ group: "圓形類", covers: ["3–6", "8–16"], inactive: 1 })).toBe(
      "圓形類：沒有符合的設定；目前只涵蓋尺寸 3–6、8–16；另有 1 筆符合，但已停用",
    );
  });

  it("names the shapes that have nothing next to those that do", () => {
    const table = { grid_code: "corner_radius", title: "R角大小", fields: [], rows: [{ code: "R-01" }] };
    expect(tableGaps({ ...table, gaps: [] })).toEqual([]);
    expect(tableGaps({ ...table, gaps: [{ group: "異形類", covers: [], inactive: 0 }] })).toEqual([
      "異形類：沒有符合的設定",
    ]);
    expect(tableGaps({ ...table, rows: [], gaps: [] })).toEqual(["沒有符合的設定"]);
  });

  it("shows a zero, and that something is blank", () => {
    expect([0, "圓形類", "", null, undefined].map(shown)).toEqual([0, "圓形類", "—", "—", "—"]);
  });

  it("shows each hardness in the unit it was measured in", () => {
    const values = annealingValues({
      ac1_temp: null,
      anneal_type: null,
      hold_temp: 720,
      hold_hours: null,
      heat_rate: 100,
      cool_rate: 10,
      cool_to_temp: 600,
      heat_treat_hardness_min: 60,
      heat_treat_hardness_max: 75,
      heat_treat_hardness_unit: "HRB",
      forming_hardness_min: 12,
      forming_hardness_max: null,
      forming_hardness_unit: "HRC",
      heat_hours: 1.7,
      cool_hours: 12,
      heat_treat_hardness_center: 68,
    }).filter((v) => v.label.includes("硬度"));
    expect(values.map((v) => `${v.label}: ${shown(v.value)}`)).toEqual([
      "熱處理硬度下限 HRB: 60",
      "熱處理硬度上限 HRB: 75",
      "熱處理硬度中心值 HRB: 68",
      "成型加工硬度下限 HRC: 12",
      "成型加工硬度上限 HRC: —",
    ]);
  });

  it("writes tolerances with their signs", () => {
    expect(toleranceText({ tol_minus: 0.05, tol_plus: 0 })).toBe("-0.05 ／ 0");
    expect(toleranceText({ tol_minus: null, tol_plus: 0.02 })).toBe("— ／ +0.02");
    expect(toleranceText({ tol_minus: null, tol_plus: null })).toBe("—");
    expect(toleranceText(undefined)).toBe("—");
  });
});
