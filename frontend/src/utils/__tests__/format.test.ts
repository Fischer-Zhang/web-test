import { describe, expect, it } from "vitest";

import { actionTag } from "../changeActions";
import { formatDateTime, isoDate } from "../format";

describe("formatDateTime", () => {
  it("uses a fixed-width 24-hour layout", () => {
    // Naive ISO string = local time, same as the API sends.
    expect(formatDateTime("2026-12-21T13:05:09")).toBe("2026/12/21 13:05:09");
  });

  it("zero-pads every part so the width never changes", () => {
    expect(formatDateTime("2026-01-02T03:04:05")).toBe("2026/01/02 03:04:05");
  });

  it("keeps midnight and noon distinguishable (no AM/PM)", () => {
    expect(formatDateTime("2026-12-21T00:30:00")).toBe("2026/12/21 00:30:00");
    expect(formatDateTime("2026-12-21T12:30:00")).toBe("2026/12/21 12:30:00");
  });

  it("reads a MySQL-style 'YYYY-MM-DD HH:MM:SS' string too", () => {
    expect(formatDateTime("2026-12-21 13:05:09")).toBe("2026/12/21 13:05:09");
  });

  it("handles the microsecond ISO strings the change log sends (DATETIME(6))", () => {
    expect(formatDateTime("2026-12-21T13:05:09.123456")).toBe("2026/12/21 13:05:09");
  });

  it("accepts a Date", () => {
    expect(formatDateTime(new Date(2026, 11, 21, 7, 8, 9))).toBe("2026/12/21 07:08:09");
  });

  it("returns the fallback for empty values", () => {
    expect(formatDateTime(null)).toBe("");
    expect(formatDateTime(undefined)).toBe("");
    expect(formatDateTime("")).toBe("");
    expect(formatDateTime(null, "—")).toBe("—");
  });

  it("shows text that is not a date as-is instead of 'Invalid Date'", () => {
    expect(formatDateTime("not a date")).toBe("not a date");
  });
});

describe("isoDate", () => {
  it("is the day on this computer's calendar, from midnight to midnight", () => {
    expect(isoDate(new Date(2026, 0, 2, 0, 0, 0))).toBe("2026-01-02");
    expect(isoDate(new Date(2026, 0, 2, 23, 59, 59))).toBe("2026-01-02");
  });
});

describe("actionTag", () => {
  it("stands out for a deletion, and copes with an action it doesn't know", () => {
    expect(actionTag("刪除")).toBe("danger");
    expect(actionTag("匯入")).toBe("info");
    expect(actionTag("constructor")).toBe("info");
  });
});
