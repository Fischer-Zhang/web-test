// Turns whatever a request can fail with into something to show. Every page
// used to answer all of it with 「操作失敗，請稍後再試」 -- the same words for
// "the server is down", "you have been logged out" and "you may not do this",
// each of which calls for something different from the user.

import { isAxiosError } from "axios";

import type { SaveErrorDetail, SaveIssue } from "@/types/api";

export type ApiProblemKind =
  | "unreachable" // no answer, or only from the proxy in front of the backend
  | "expired" // not logged in any more
  | "forbidden"
  | "missing"
  | "invalid" // the data has to be corrected
  | "stale" // someone else changed it first: the page has to be reloaded
  | "server"
  | "other";

export interface ApiProblem {
  kind: ApiProblemKind;
  title: string;
  /** Details to list below the title. */
  lines: string[];
  issues: SaveIssue[];
}

interface FastApiIssue {
  loc?: (string | number)[];
  msg?: string;
}

function problem(kind: ApiProblemKind, title: string, lines: string[] = [], issues: SaveIssue[] = []): ApiProblem {
  return { kind, title, lines, issues };
}

function asList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((v): v is string => typeof v === "string") : [];
}

export function describeError(err: unknown): ApiProblem {
  if (!isAxiosError(err)) return problem("other", "操作失敗，請重新整理頁面後再試一次。");
  if (!err.response) return problem("unreachable", "連不到伺服器，請確認網路連線後再試一次。");

  const { status, data } = err.response;
  const raw: unknown = (data as { detail?: unknown } | null | undefined)?.detail;
  const text = typeof raw === "string" ? raw : "";
  const detail: SaveErrorDetail = raw && typeof raw === "object" && !Array.isArray(raw) ? raw : {};
  const issues = Array.isArray(detail.issues) ? detail.issues : [];

  switch (status) {
    case 401:
      return problem("expired", "登入已過期，請重新登入。");
    case 403:
      return problem("forbidden", "你的帳號沒有這項權限。");
    case 404:
      return problem("missing", text || "找不到這筆資料，可能已經被刪除。");
    case 409: {
      const kind = detail.reason === "duplicate" ? "invalid" : detail.reason === "busy" ? "other" : "stale";
      return problem(
        kind,
        detail.message || text || "資料已被其他人修改，這次沒有儲存任何資料。",
        [...asList(detail.conflicts), ...asList(detail.duplicates)],
        issues,
      );
    }
    case 422: {
      if (text) return problem("invalid", text);
      const errors = asList(detail.errors);
      if (errors.length) return problem("invalid", "請修正以下問題", errors, issues);
      // FastAPI's own request check: a value of the wrong type. No page should
      // get here, so there is no wording for it beyond naming the field.
      const fields = (Array.isArray(raw) ? (raw as FastApiIssue[]) : []).map(
        (i) => `‧${String(i.loc?.at(-1) ?? "")}：${i.msg ?? ""}`,
      );
      return problem("invalid", "送出的資料格式不正確，請檢查後再試。", fields);
    }
    // The proxy (Caddy) answers these itself while the backend is restarting.
    case 502:
    case 503:
    case 504:
      return problem("unreachable", text || "伺服器目前沒有回應，請稍後再試。");
    default:
      if (status >= 500) {
        return problem("server", "伺服器發生錯誤，請稍後再試；如果一直這樣，請通知系統管理者。");
      }
      return problem("other", text || "操作失敗，請稍後再試。");
  }
}

/** For a toast: the title plus the details, if there are only a few. */
export function errorText(err: unknown): string {
  const { title, lines } = describeError(err);
  return lines.length ? `${title}：${lines.map((l) => l.replace(/^‧/, "")).join("；")}` : title;
}
