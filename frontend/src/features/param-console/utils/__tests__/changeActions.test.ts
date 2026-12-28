import { describe, expect, it } from "vitest";

import { actionTag } from "../changeActions";

describe("actionTag", () => {
  it("stands out for a deletion, and copes with an action it doesn't know", () => {
    expect(actionTag("刪除")).toBe("danger");
    expect(actionTag("匯入")).toBe("info");
    expect(actionTag("constructor")).toBe("info");
  });
});
