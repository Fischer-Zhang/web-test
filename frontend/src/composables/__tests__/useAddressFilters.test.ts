import { createApp, nextTick } from "vue";
import { createMemoryHistory, createRouter, type Router } from "vue-router";
import { describe, expect, it } from "vitest";

import { type AddressFilters, useAddressFilters } from "../useAddressFilters";

async function setUp(address: string) {
  const page = { render: () => null };
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/list", component: page },
      { path: "/other", component: page },
    ],
  });
  await router.push(address);
  const app = createApp(page);
  app.use(router);
  const loads: string[] = [];
  const filters = app.runWithContext(() => useAddressFilters(["keyword", "status"]));
  filters.follow(() => loads.push(router.currentRoute.value.fullPath));
  return { router, loads, filters };
}

async function settle(router: Router): Promise<void> {
  // A navigation takes a few turns of the event loop.
  await new Promise((resolve) => setTimeout(resolve));
  await router.isReady();
  await nextTick();
}

const shown = (f: AddressFilters<"keyword" | "status">) => ({ ...f.applied.value, page: f.page.value });

describe("useAddressFilters", () => {
  it("starts with what the address says, and loads at once", async () => {
    const { filters, loads } = await setUp("/list?keyword=S45&page=3");
    expect(filters.draft).toEqual({ keyword: "S45", status: "" });
    expect(shown(filters)).toEqual({ keyword: "S45", status: "", page: 3 });
    expect(loads).toHaveLength(1);
  });

  it("loads what is in the form only once it is applied, from the first page", async () => {
    const { router, filters, loads } = await setUp("/list?page=3");
    filters.draft.keyword = "  S45 ";
    await settle(router);
    expect(loads).toHaveLength(1);

    filters.apply({ status: "停用" });
    await settle(router);
    expect(router.currentRoute.value.query).toEqual({ keyword: "S45", status: "停用" });
    expect(shown(filters)).toEqual({ keyword: "S45", status: "停用", page: 1 });
    expect(loads).toHaveLength(2);
  });

  it("keeps the filters, but not half-typed ones, when turning the page", async () => {
    const { router, filters } = await setUp("/list?keyword=S45");
    filters.draft.keyword = "S4";
    filters.toPage(2);
    await settle(router);
    expect(shown(filters)).toEqual({ keyword: "S45", status: "", page: 2 });
  });

  it("loads again when the same thing is asked for again", async () => {
    const { router, filters, loads } = await setUp("/list?keyword=S45");
    filters.apply();
    await settle(router);
    expect(loads).toHaveLength(2);
  });

  it("follows a link to the same page with other filters", async () => {
    const { router, filters, loads } = await setUp("/list?keyword=S45");
    await router.push("/list?status=停用");
    await settle(router);
    expect(filters.draft).toEqual({ keyword: "", status: "停用" });
    expect(loads).toHaveLength(2);
  });

  it("stays out of it once the page is being left", async () => {
    const { router, loads } = await setUp("/list?keyword=S45");
    await router.push("/other?keyword=x");
    await settle(router);
    expect(loads).toHaveLength(1);
  });

  it.each(["abc", "0", "-2", "1.7"])("takes page=%s for the first page", async (page) => {
    const { filters } = await setUp(`/list?page=${page}`);
    expect(filters.page.value).toBe(1);
  });
});
