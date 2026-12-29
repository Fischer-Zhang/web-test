import { describe, expect, it } from "vitest";

import type { Hardness } from "../../types";
import { hardnessRange, hardnessText } from "../hardness";

const HARDNESS: Hardness = {
  heat_treat_hardness_min: 60,
  heat_treat_hardness_max: 75.5,
  heat_treat_hardness_unit: "HRB",
  forming_hardness_min: null,
  forming_hardness_max: 22,
  forming_hardness_unit: "HRC",
};

describe("hardnessRange", () => {
  it("keeps the two kinds apart and has one limit when the other is open", () => {
    expect(hardnessRange(HARDNESS, "heat_treat")).toBe("60~75.5");
    expect(hardnessRange(HARDNESS, "forming")).toBe("≤22");
    expect(hardnessRange({ ...HARDNESS, forming_hardness_max: null }, "forming")).toBe("");
  });
});

describe("hardnessText", () => {
  it("has the unit of its own kind", () => {
    expect(hardnessText(HARDNESS, "heat_treat")).toBe("60~75.5 HRB");
    expect(hardnessText(HARDNESS, "forming")).toBe("≤22 HRC");
  });

  it("is empty without a value, whatever the unit says", () => {
    expect(hardnessText({ ...HARDNESS, forming_hardness_max: null }, "forming")).toBe("");
    expect(hardnessText(null, "forming")).toBe("");
  });

  it("does not make up a unit", () => {
    expect(hardnessText({ ...HARDNESS, forming_hardness_unit: null }, "forming")).toBe("≤22");
  });
});
