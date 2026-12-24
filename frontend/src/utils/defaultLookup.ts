// 預設值查詢: what is asked, and how the answers are put into words.

import type { AnnealingDetail, GridRowData, ResolvedGap, ResolvedTable } from "@/types/api";

export interface Question {
  shape: string;
  size: string;
  steel: string;
  customer: string;
  pass: string;
}

/** As the form takes it: digits typed with a Chinese input method count too. */
export const plainText = (text: string): string => text.normalize("NFKC").trim();

/** Why this can't be looked up; "" when it can. */
export function questionProblem({ size, pass }: Question): string {
  const isNumber = (text: string): boolean => Number(text) > 0 && Number.isFinite(Number(text));
  if (plainText(size) !== "" && !isNumber(plainText(size))) return "尺寸請填大於 0 的數字";
  if (plainText(pass) !== "" && !(isNumber(plainText(pass)) && Number.isInteger(Number(plainText(pass))))) {
    return "退次請填 1、2、3 這樣的整數";
  }
  return "";
}

/** A shape or a pass by itself doesn't lead to any default. */
export function canBeAsked(question: Question): boolean {
  const { size, steel, customer } = question;
  return questionProblem(question) === "" && [size, steel, customer].some(Boolean);
}

export function questionParams(question: Question): Record<string, string | undefined> {
  return {
    size: question.size || undefined,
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
  return [
    { label: "退火型式", value: a.anneal_type },
    { label: "保溫溫度 ℃", value: a.hold_temp },
    { label: "保溫時數 h", value: a.hold_hours },
    { label: "升溫速率 ℃/h", value: a.heat_rate },
    { label: "升溫時數 h", value: a.heat_hours },
    { label: "爐冷速率 ℃/h", value: a.cool_rate },
    { label: "爐冷至 ℃", value: a.cool_to_temp },
    { label: "爐冷時數 h", value: a.cool_hours },
    { label: "HRB 下限", value: a.hrb_min },
    { label: "HRB 上限", value: a.hrb_max },
    { label: "HRB 中心值", value: a.hrb_center },
    { label: "AC1 溫度 ℃", value: a.ac1_temp },
  ];
}
