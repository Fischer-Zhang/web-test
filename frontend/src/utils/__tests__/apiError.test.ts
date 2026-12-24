import { describe, expect, it } from "vitest";

import { describeError, errorText } from "../apiError";

function httpError(status: number, data?: unknown) {
  return { isAxiosError: true, message: `HTTP ${status}`, response: { status, data } };
}

describe("describeError", () => {
  it("tells no answer at all apart from a refusal", () => {
    expect(describeError({ isAxiosError: true, code: "ERR_NETWORK", message: "Network Error" })).toMatchObject({
      kind: "unreachable",
      title: "連不到伺服器，請確認網路連線後再試一次。",
    });
    expect(describeError(httpError(401, { detail: "尚未登入" })).kind).toBe("expired");
    expect(describeError(httpError(403, "缺少必要的請求標頭")).kind).toBe("forbidden");
  });

  it("treats the proxy's own answers as unreachable, keeping the backend's reason if there is one", () => {
    expect(describeError(httpError(502, "")).kind).toBe("unreachable");
    expect(describeError(httpError(503, { detail: "目前連不上資料庫，請稍後再試。" }))).toMatchObject({
      kind: "unreachable",
      title: "目前連不上資料庫，請稍後再試。",
    });
  });

  it("lists what has to be corrected, with the cells", () => {
    const issues = [{ row: 0, columns: ["code"], message: "代碼 不可空白" }];
    expect(describeError(httpError(422, { detail: { errors: ["‧RO-01：代碼 不可空白"], issues } }))).toEqual({
      kind: "invalid",
      title: "請修正以下問題",
      lines: ["‧RO-01：代碼 不可空白"],
      issues,
    });
  });

  it("tells the three kinds of conflict apart, each needs something else", () => {
    const stale = { reason: "stale", message: "以下資料已被其他人修改", conflicts: ["RO-01"], duplicates: [] };
    expect(describeError(httpError(409, { detail: stale }))).toMatchObject({
      kind: "stale", // reload
      title: "以下資料已被其他人修改",
      lines: ["RO-01"],
    });
    const duplicate = { reason: "duplicate", message: "重複", conflicts: [], duplicates: ["新增的第 1 筆"] };
    expect(describeError(httpError(409, { detail: duplicate }))).toMatchObject({
      kind: "invalid", // correct the data
      lines: ["新增的第 1 筆"],
    });
    const busy = { reason: "busy", message: "請稍後再按一次儲存", conflicts: [], duplicates: [] };
    expect(describeError(httpError(409, { detail: busy }))).toMatchObject({
      kind: "other", // just try again
      title: "請稍後再按一次儲存",
      lines: [],
    });
  });

  it("uses a plain text reason as it is", () => {
    expect(describeError(httpError(422, { detail: "目前密碼不正確" })).title).toBe("目前密碼不正確");
    expect(describeError(httpError(404, { detail: "找不到這個鋼種" })).title).toBe("找不到這個鋼種");
  });

  it("copes with FastAPI's own validation answer", () => {
    const detail = [{ loc: ["body", "segments", 0, "code"], msg: "Input should be a valid string" }];
    const p = describeError(httpError(422, { detail }));
    expect(p.kind).toBe("invalid");
    expect(p.lines).toEqual(["‧code：Input should be a valid string"]);
  });

  it("never shows internals of a server error", () => {
    const p = describeError(httpError(500, "Traceback (most recent call last)"));
    expect(p.kind).toBe("server");
    expect(p.title).not.toContain("Traceback");
  });

  it("survives something that is not a request error", () => {
    expect(describeError(new TypeError("x is undefined")).kind).toBe("other");
    expect(describeError(undefined).kind).toBe("other");
  });
});

describe("errorText", () => {
  it("is one line, for a toast", () => {
    const detail = { errors: ["‧密碼太短", "‧顯示名稱 不可空白"] };
    expect(errorText(httpError(422, { detail }))).toBe("請修正以下問題：密碼太短；顯示名稱 不可空白");
    expect(errorText(httpError(403))).toBe("你的帳號沒有這項權限。");
  });
});
