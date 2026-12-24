import { describe, expect, it } from "vitest";

import { passwordProblems } from "../password";

const wrong = (current: string, next: string, repeated: string): string[] =>
  Object.entries(passwordProblems({ current, next, repeated }))
    .filter(([, text]) => text !== "")
    .map(([box]) => box);

describe("passwordProblems", () => {
  it("accepts a new password typed the same way twice", () => {
    expect(wrong("old password", "new password", "new password")).toEqual([]);
  });

  it("points at the box that has to be corrected", () => {
    expect(wrong("", "new password", "new password")).toEqual(["current"]);
    expect(wrong("old password", "short", "short")).toEqual(["next"]);
    expect(wrong("old password", "old password", "old password")).toEqual(["next"]);
    expect(wrong("old password", "new password", "new passwort")).toEqual(["repeated"]);
    expect(wrong("", "", "")).toEqual(["current", "next"]);
  });

  it("does not trim: a space is part of the password", () => {
    expect(wrong("old password", "new password", "new password ")).toEqual(["repeated"]);
  });
});
