import type { Hardness } from "../types";
import { rangeText } from "./steelForm";

/** What annealing leaves, and what forming then makes of it. */
export const HARDNESS_KINDS = { heat_treat: "熱處理", forming: "成型加工" } as const;
export type HardnessKind = keyof typeof HARDNESS_KINDS;

/** "60~75", "≤22", or "" when the grade has none. */
export function hardnessRange(of: Hardness, kind: HardnessKind): string {
  return rangeText(of[`${kind}_hardness_min`], of[`${kind}_hardness_max`], "~");
}

/** The same with its unit, for a column that has both: "60~75 HRB". */
export function hardnessText(of: Hardness | null, kind: HardnessKind): string {
  const range = of && hardnessRange(of, kind);
  return range ? `${range} ${of[`${kind}_hardness_unit`] ?? ""}`.trimEnd() : "";
}
