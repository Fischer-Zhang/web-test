import { describe, expect, it } from "vitest";

import type { CustomAnnealRow } from "../../types";
import { customTable } from "../customAnneal";

const row = (changes: Partial<CustomAnnealRow>): CustomAnnealRow => ({
  record_key: null,
  customer_product: "測試客戶",
  model_category: "T1",
  steel_grade: "S55C",
  size_min_mm: null,
  size_max_mm: 16,
  anneal_pass_no: 1,
  soak_temp: 700,
  soak_hours: 8,
  hardness_min: 78,
  hardness_max: 86,
  hardness_target: 82,
  ...changes,
});

const shown = (rows: CustomAnnealRow[]) => {
  const { passNumbers, products } = customTable(rows);
  return {
    passNumbers,
    products: products.map(({ first, passes }) => [
      first.size_max_mm,
      first.hardness_max,
      ...passes.map((pass) => pass?.soak_temp ?? null),
    ]),
  };
};

describe("customTable", () => {
  it("has the passes of a product side by side, and the products in the order they came in", () => {
    const rows = [
      row({ size_max_mm: 20 }),
      row({ size_max_mm: 20, anneal_pass_no: 2, soak_temp: 680 }),
      row({}),
      row({ anneal_pass_no: 2, soak_temp: 660 }),
    ];
    expect(shown(rows)).toEqual({
      passNumbers: [1, 2],
      products: [
        [20, 86, 700, 680],
        [16, 86, 700, 660],
      ],
    });
  });

  it("keeps the place of a pass that a product does not have", () => {
    const rows = [row({ anneal_pass_no: 3, soak_temp: 620 }), row({ size_max_mm: 20 })];
    expect(shown(rows)).toEqual({
      passNumbers: [1, 3],
      products: [
        [16, 86, null, 620],
        [20, 86, 700, null],
      ],
    });
  });

  it("does not hide it when the passes of a product aim for different hardnesses", () => {
    const rows = [row({}), row({ anneal_pass_no: 2, soak_temp: 680, hardness_max: 90 })];
    expect(shown(rows).products).toEqual([
      [16, 86, 700, null],
      [16, 90, null, 680],
    ]);
  });

  it("tells one size from a range that ends there", () => {
    expect(customTable([row({}), row({ size_min_mm: 12 })]).products).toHaveLength(2);
  });
});
