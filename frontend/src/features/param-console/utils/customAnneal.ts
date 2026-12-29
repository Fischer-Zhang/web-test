import type { CustomAnnealRow } from "../types";

/** One product of a customer. The database has a row for each of its annealing passes. */
export interface CustomProduct {
  /** Its first pass. Customer, grade, size and hardness are the same in all of them. */
  first: CustomAnnealRow;
  /** One for each of the table's pass numbers; null where this product has no such pass. */
  passes: (CustomAnnealRow | null)[];
}

/**
 * What the report shows: a row for each product, with its passes side by side.
 * A product whose passes aim for different hardnesses gets a row for each of
 * them, so that nothing is left out.
 */
export function customTable(rows: CustomAnnealRow[]): { passNumbers: number[]; products: CustomProduct[] } {
  const passNumbers = [...new Set(rows.map((row) => row.anneal_pass_no))].sort((a, b) => a - b);
  const products = new Map<string, CustomProduct>();
  for (const row of rows) {
    const key = JSON.stringify([
      row.customer_product,
      row.model_category,
      row.steel_grade,
      row.size_min_mm,
      row.size_max_mm,
      row.hardness_min,
      row.hardness_max,
      row.hardness_target,
    ]);
    const product = products.get(key) ?? { first: row, passes: passNumbers.map(() => null) };
    product.passes[passNumbers.indexOf(row.anneal_pass_no)] = row;
    products.set(key, product);
  }
  return { passNumbers, products: [...products.values()] };
}
