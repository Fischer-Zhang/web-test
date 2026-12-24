import { ElMessageBox } from "element-plus";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import { explainFailedPageLoads } from "../failedPageLoads";

vi.mock("element-plus", () => ({ ElMessageBox: { confirm: vi.fn() } }));
const confirm = vi.mocked(ElMessageBox.confirm);
const pushState = vi.fn();
const reload = vi.fn();

const page = { render: () => null };

/** What Vite's wrapper around import() does when the file can't be loaded. */
function missingFile(): Promise<never> {
  const error = new TypeError("the wording depends on the browser");
  window.dispatchEvent(Object.assign(new Event("vite:preloadError"), { payload: error }));
  return Promise.reject(error);
}

async function setUp(start = "/here") {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/here", component: page },
      { path: "/gone", component: missingFile },
      { path: "/broken", component: page, beforeEnter: () => Promise.reject(new Error("a bug")) },
    ],
  });
  explainFailedPageLoads(router);
  await router.push(start).catch(() => {});
  return router;
}

const settle = () => new Promise((resolve) => setTimeout(resolve));

describe("explainFailedPageLoads", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal("window", Object.assign(new EventTarget(), { history: { pushState }, location: { reload } }));
  });

  it("offers to load the site again, at the page that was asked for", async () => {
    const router = await setUp();
    confirm.mockResolvedValue("confirm" as never);
    await expect(router.push("/gone?size=12")).rejects.toThrow();
    await settle();
    expect(confirm).toHaveBeenCalledOnce();
    expect(pushState).toHaveBeenCalledWith(null, "", "/gone?size=12");
    expect(reload).toHaveBeenCalledOnce();
  });

  it("leaves everything as it is when that is declined, and asks again next time", async () => {
    const router = await setUp();
    confirm.mockRejectedValue("cancel");
    for (const times of [1, 2]) {
      await expect(router.push("/gone")).rejects.toThrow();
      await settle();
      expect(confirm).toHaveBeenCalledTimes(times);
    }
    expect(router.currentRoute.value.path).toBe("/here");
    expect(reload).not.toHaveBeenCalled();
  });

  it("asks once for a double click", async () => {
    const router = await setUp();
    confirm.mockReturnValue(new Promise(() => {}));
    await Promise.allSettled([router.push("/gone"), router.push("/gone?again=1")]);
    await expect(router.push("/gone")).rejects.toThrow();
    expect(confirm).toHaveBeenCalledOnce();
  });

  it("has no page to stay on when the very first one fails", async () => {
    confirm.mockResolvedValue("confirm" as never);
    await setUp("/gone");
    await settle();
    expect(confirm.mock.calls[0][2]).toMatchObject({ showCancelButton: false });
    expect(pushState).not.toHaveBeenCalled();
    expect(reload).toHaveBeenCalledOnce();
  });

  it("does not blame an update for other errors", async () => {
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    const router = await setUp();
    await expect(router.push("/broken")).rejects.toThrow("a bug");
    expect(confirm).not.toHaveBeenCalled();
    expect(log).toHaveBeenCalledWith(expect.objectContaining({ message: "a bug" }));
    log.mockRestore();
  });
});
