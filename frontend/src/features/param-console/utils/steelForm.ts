// The rules behind the steel grade form (pages/SteelGradeEditView.vue): what
// counts as changed, what is sent, which box a complaint belongs to. Plain
// data in, plain data out, like utils/gridRows.ts.

import type { SaveIssue } from "@/types/api";

import type { AnnealingPayload, CompositionPayload, SteelGradeDetail, SteelGradeSaveRequest } from "../types";
import { type CellProblems, collectCellProblems } from "./cellProblems";

const BASIC_COLUMNS = [
  "name",
  "code",
  "short_name",
  "standard",
  "category",
  "subcategory",
  "status",
  "other_elements",
  "characteristics",
  "remarks",
] as const;
export type BasicColumn = (typeof BASIC_COLUMNS)[number];

export interface CompositionRow {
  uid: number;
  element: string;
  min_pct: number | null;
  max_pct: number | null;
  /** As the server sent it; null for a row added here. */
  loaded: CompositionPayload | null;
}

export interface GradeForm {
  basic: Record<BasicColumn, string>;
  compositions: CompositionRow[];
  hasAnnealing: boolean;
  /** Kept while the box is unticked: ticking it again brings the values back. */
  annealing: AnnealingPayload;
}

const NO_ANNEALING: AnnealingPayload = {
  ac1_temp: null,
  anneal_type: null,
  hold_temp: null,
  hold_hours: null,
  heat_rate: null,
  cool_rate: null,
  cool_to_temp: null,
  heat_treat_hardness_min: null,
  heat_treat_hardness_max: null,
  heat_treat_hardness_unit: null,
  forming_hardness_min: null,
  forming_hardness_max: null,
  forming_hardness_unit: null,
};
const ANNEALING_COLUMNS = Object.keys(NO_ANNEALING) as (keyof AnnealingPayload)[];

let lastUid = 0;

export function newComposition(): CompositionRow {
  return { uid: ++lastUid, element: "", min_pct: null, max_pct: null, loaded: null };
}

export function blankForm(): GradeForm {
  const basic = Object.fromEntries(BASIC_COLUMNS.map((c) => [c, ""])) as Record<BasicColumn, string>;
  return {
    basic: { ...basic, status: "使用中" },
    compositions: [newComposition()],
    hasAnnealing: false,
    annealing: { ...NO_ANNEALING },
  };
}

export function formOf(detail: SteelGradeDetail): GradeForm {
  const basic = Object.fromEntries(BASIC_COLUMNS.map((c) => [c, detail[c] ?? ""])) as Record<BasicColumn, string>;
  const { annealing } = detail;
  return {
    basic,
    compositions: detail.compositions.map((c) => ({
      uid: ++lastUid,
      element: c.element,
      min_pct: c.min_pct,
      max_pct: c.max_pct,
      loaded: c,
    })),
    hasAnnealing: annealing !== null,
    annealing: annealing
      ? (Object.fromEntries(ANNEALING_COLUMNS.map((c) => [c, annealing[c]])) as unknown as AnnealingPayload)
      : { ...NO_ANNEALING },
  };
}

/** Same as the backend's range_text(). */
export function rangeText(low: number | null, high: number | null, between = "-"): string {
  if (low !== null && high !== null) return low === high ? `${low}` : `${low}${between}${high}`;
  if (high !== null) return `≤${high}`;
  if (low !== null) return `≥${low}`;
  return "";
}

/**
 * The text stored next to an element's numbers. Imported data has its own ways
 * of writing it, which stay until the numbers are edited (db/business-rules.md
 * §8: 「沒改過的元素保留原始文字寫法」).
 */
export function compositionText(row: CompositionRow): string {
  const { loaded } = row;
  const untouched =
    loaded !== null &&
    row.element === loaded.element &&
    row.min_pct === loaded.min_pct &&
    row.max_pct === loaded.max_pct;
  return untouched ? (loaded.raw_text ?? "") : rangeText(row.min_pct, row.max_pct);
}

// ---- single boxes --------------------------------------------------------
// Named by path: "name", "annealing.hold_temp", "compositions.<uid>.min_pct".

export function fieldText(form: GradeForm, path: string): string {
  const [section, second, third] = path.split(".");
  if (second === undefined) return form.basic[section as BasicColumn].trim();
  if (section === "annealing") return String(form.annealing[second as keyof AnnealingPayload] ?? "").trim();
  const row = form.compositions.find((c) => c.uid === Number(second));
  return String(row?.[third as "element" | "min_pct" | "max_pct"] ?? "");
}

export function isFieldChanged(form: GradeForm, loaded: GradeForm | null, path: string): boolean {
  return loaded !== null && fieldText(form, path) !== fieldText(loaded, path);
}

const isBlankComposition = (row: CompositionRow): boolean =>
  row.element === "" && row.min_pct === null && row.max_pct === null;

const compositionPaths = (row: CompositionRow): string[] =>
  ["element", "min_pct", "max_pct"].map((c) => `compositions.${row.uid}.${c}`);

const removedCompositions = (form: GradeForm, loaded: GradeForm): CompositionRow[] =>
  loaded.compositions.filter((old) => !form.compositions.some((row) => row.uid === old.uid));

/** 「修改 3 處」 (or 「新鋼種」 for one that isn't stored yet); "" when there is
 * nothing to save. */
export function describeGradeChanges(form: GradeForm, loaded: GradeForm | null): string {
  if (loaded === null) {
    const touched =
      BASIC_COLUMNS.some((c) => c !== "status" && fieldText(form, c) !== "") ||
      form.compositions.some((row) => !isBlankComposition(row)) ||
      form.hasAnnealing;
    return touched ? "新鋼種" : "";
  }
  const changed = (path: string): boolean => isFieldChanged(form, loaded, path);
  let count = BASIC_COLUMNS.filter(changed).length;
  count += form.compositions.filter((row) => compositionPaths(row).some(changed)).length;
  count += removedCompositions(form, loaded).length;
  if (form.hasAnnealing !== loaded.hasAnnealing) count += 1;
  else if (form.hasAnnealing) count += ANNEALING_COLUMNS.filter((c) => changed(`annealing.${c}`)).length;
  return count ? `修改 ${count} 處` : "";
}

/** What the next save removes from the grade, for the question before it. */
export function describeGradeDeletions(form: GradeForm, loaded: GradeForm | null): string[] {
  if (loaded === null) return [];
  const lines = removedCompositions(form, loaded).map((row) => {
    const text = compositionText(row);
    return `化學成分 ${row.element}${text ? `（${text}）` : ""}`;
  });
  if (loaded.hasAnnealing && !form.hasAnnealing) lines.push("整組標準退火條件");
  return lines;
}

export interface GradeSavePlan {
  payload: SteelGradeSaveRequest;
  /** The row each entry of `payload.compositions` came from. */
  compositionUids: number[];
}

export function planGradeSave(form: GradeForm, version: number | null): GradeSavePlan {
  const rows = form.compositions.filter((row) => !isBlankComposition(row));
  const { name, standard, category, status, ...optional } = form.basic;
  return {
    payload: {
      name,
      standard,
      category,
      status,
      code: optional.code || null,
      short_name: optional.short_name || null,
      subcategory: optional.subcategory || null,
      other_elements: optional.other_elements || null,
      characteristics: optional.characteristics || null,
      remarks: optional.remarks || null,
      version,
      compositions: rows.map((row) => ({
        element: row.element,
        min_pct: row.min_pct,
        max_pct: row.max_pct,
        raw_text: compositionText(row),
      })),
      annealing: form.hasAnnealing
        ? {
            ...form.annealing,
            anneal_type: form.annealing.anneal_type || null,
            heat_treat_hardness_unit: form.annealing.heat_treat_hardness_unit || null,
            forming_hardness_unit: form.annealing.forming_hardness_unit || null,
          }
        : null,
    },
    compositionUids: rows.map((row) => row.uid),
  };
}

/** The complaints by path. The server counts the elements it was sent, which
 * leaves out blank rows, so its positions have to be turned back into rows. */
export function gradeProblems(issues: SaveIssue[], form: GradeForm, compositionUids: number[]): CellProblems {
  const toPath = (column: string): string =>
    column.replace(/^compositions\.(\d+)\./, (_, index) => `compositions.${compositionUids[Number(index)]}.`);
  return collectCellProblems(
    issues.map((issue) => ({ ...issue, columns: issue.columns.map(toPath) })),
    [0],
    (_, path) => fieldText(form, path),
  );
}
