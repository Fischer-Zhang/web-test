import { describe, expect, it } from "vitest";

import {
  canBeAsked,
  nothingFound,
  plainText,
  type Question,
  questionParams,
  questionProblem,
  shown,
  tableGaps,
} from "../defaultLookup";
import { toleranceText } from "../toleranceRows";

const asked = (values: Partial<Question>): Question => ({
  shape: "",
  size: "",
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

  it("writes tolerances with their signs", () => {
    expect(toleranceText({ tol_minus: 0.05, tol_plus: 0 })).toBe("-0.05 ／ 0");
    expect(toleranceText({ tol_minus: null, tol_plus: 0.02 })).toBe("— ／ +0.02");
    expect(toleranceText({ tol_minus: null, tol_plus: null })).toBe("—");
    expect(toleranceText(undefined)).toBe("—");
  });
});
