// 預設值查詢: what is asked, and how the answers are put into words.

import type { AnnealingDetail, GridRowData, ResolvedGap, ResolvedTable } from "../types";

export interface Question {
  shape: string;
  size: string;
  width: string;
  height: string;
  diagonal: string;
  steel: string;
  customer: string;
  pass: string;
}

/** As the form takes it: digits typed with a Chinese input method count too. */
export const plainText = (text: string): string => text.normalize("NFKC").trim();

export type SizeName = "size" | "width" | "height" | "diagonal";
export const SIZE_NAMES: SizeName[] = ["size", "width", "height", "diagonal"];
const LABELS: Record<SizeName, string> = { size: "尺寸", width: "寬", height: "高", diagonal: "對角" };

export interface SizeBox {
  name: SizeName;
  label: string;
}

/**
 * The sizes to ask for: one for each thing that is measured on the shape
 * (`dimensions`, from 公差清單), a single one while no shape is chosen. One
 * that `asked` has a value for is always there: an address may say anything,
 * and nothing may narrow the answer down unseen.
 */
export function sizeBoxes(dimensions: Record<string, string[]>, shape: string, asked: Question): SizeBox[] {
  const measured = dimensions[shape] ?? [];
  // 直徑 and 對邊: whatever has no box of its own goes by the plain size.
  const plain = measured.filter((param) => !SIZE_NAMES.some((name) => LABELS[name] === param));
  return SIZE_NAMES.filter((name) => {
    if (asked[name] !== "") return true;
    return name === "size" ? plain.length > 0 || measured.length === 0 : measured.includes(LABELS[name]);
  }).map((name) => ({ name, label: name === "size" && plain.length ? plain.join("／") : LABELS[name] }));
}

/** What the sizes of this shape are not used for, or only one of them is. */
export function sizeHint(boxes: SizeBox[]): string {
  const has = (name: SizeName): boolean => boxes.some((b) => b.name === name);
  if (has("size") || !has("height")) return "";
  return "R角用「高」查。直棒、盤線型體和退火客製只有一個尺寸，不會拿寬、高去查；要查的話請清掉形狀，改填尺寸。";
}

export const hasSize = (question: Question): boolean => SIZE_NAMES.some((name) => question[name] !== "");

/** Why this can't be looked up; "" when it can. */
export function questionProblem(question: Question): string {
  const isNumber = (text: string): boolean => Number(text) > 0 && Number.isFinite(Number(text));
  const wrong = SIZE_NAMES.find((n) => plainText(question[n]) !== "" && !isNumber(plainText(question[n])));
  if (wrong) return `${LABELS[wrong]}請填大於 0 的數字`;
  const { pass } = question;
  if (plainText(pass) !== "" && !(isNumber(plainText(pass)) && Number.isInteger(Number(plainText(pass))))) {
    return "退次請填 1、2、3 這樣的整數";
  }
  return "";
}

/** A shape or a pass by itself doesn't lead to any default. */
export function canBeAsked(question: Question): boolean {
  const { steel, customer } = question;
  return questionProblem(question) === "" && (hasSize(question) || steel !== "" || customer !== "");
}

export function questionParams(question: Question): Record<string, string | undefined> {
  return {
    size: question.size || undefined,
    width: question.width || undefined,
    height: question.height || undefined,
    diagonal: question.diagonal || undefined,
    shape: question.shape || undefined,
    steel_grade: question.steel || undefined,
    customer: question.customer || undefined,
    pass_no: question.pass || undefined,
  };
}

/** Why there is nothing to show, as far as that can be told. */
export function nothingFound({ group = "", covers = [], inactive = 0 }: Partial<ResolvedGap> = {}): string {
  const reasons = [
    "沒有符合的設定",
    covers.length ? `目前只涵蓋尺寸 ${covers.join("、")}` : "",
    inactive ? `另有 ${inactive} 筆符合，但已停用` : "",
  ];
  return `${group ? `${group}：` : ""}${reasons.filter(Boolean).join("；")}`;
}

/** One line for each group that has nothing; also when the table is empty. */
export const tableGaps = ({ rows, gaps }: ResolvedTable): string[] =>
  rows.length + gaps.length === 0 ? [nothingFound()] : gaps.map(nothingFound);

/** As it reads in a table or a list: a blank one has to show as blank. */
export const shown = (value: string | number | null | undefined): string | number =>
  value === null || value === undefined || value === "" ? "—" : value;

export interface LabelledValue {
  label: string;
  value: string | number | null;
}

export function rowValues(table: ResolvedTable, row: GridRowData): LabelledValue[] {
  return table.fields.map((f) => ({ label: f.label, value: row[f.column_name] ?? null }));
}

export function annealingValues(a: AnnealingDetail): LabelledValue[] {
  // Unlike the others, the unit is the grade's own: 20 is soft in HRB and hard in HRC.
  const hardness = (name: string, unit: string | null): string => (unit ? `${name} ${unit}` : name);
  return [
    { label: "退火型式", value: a.anneal_type },
    { label: "保溫溫度 ℃", value: a.hold_temp },
    { label: "保溫時數 h", value: a.hold_hours },
    { label: "升溫速率 ℃/h", value: a.heat_rate },
    { label: "升溫時數 h", value: a.heat_hours },
    { label: "爐冷速率 ℃/h", value: a.cool_rate },
    { label: "爐冷至 ℃", value: a.cool_to_temp },
    { label: "爐冷時數 h", value: a.cool_hours },
    { label: hardness("熱處理硬度下限", a.heat_treat_hardness_unit), value: a.heat_treat_hardness_min },
    { label: hardness("熱處理硬度上限", a.heat_treat_hardness_unit), value: a.heat_treat_hardness_max },
    { label: hardness("熱處理硬度中心值", a.heat_treat_hardness_unit), value: a.heat_treat_hardness_center },
    { label: hardness("成型加工硬度下限", a.forming_hardness_unit), value: a.forming_hardness_min },
    { label: hardness("成型加工硬度上限", a.forming_hardness_unit), value: a.forming_hardness_max },
    { label: "AC1 溫度 ℃", value: a.ac1_temp },
  ];
}
