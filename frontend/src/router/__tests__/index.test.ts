import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useAuthStore } from "@/stores/auth";
import type { UserRole } from "@/types/api";

import { features } from "../features";

// The site's real router, only without a browser and without loading the pages.
vi.stubGlobal("window", new EventTarget());
vi.stubGlobal("document", { title: "the site", querySelector: () => null });
vi.stubGlobal("history", {});
vi.mock("element-plus", () => ({ ElMessageBox: {} }));
vi.mock("vue-router", async (original) => {
  const real = await original<typeof import("vue-router")>();
  return { ...real, createWebHistory: () => real.createMemoryHistory() };
});
const { default: router } = await import("../index");
for (const { components } of router.getRoutes()) if (components) components.default = { render: () => null };

function logIn(role: UserRole | null): void {
  setActivePinia(createPinia());
  const auth = useAuthStore();
  auth.initialized = true;
  if (role) auth.setUser({ id: 1, username: "a", display_name: "A", role });
}

async function open(address: string) {
  await router.push(address);
  return router.currentRoute.value;
}

describe.each(features.map((feature) => [feature.key, feature] as const))("/%s", (key, feature) => {
  beforeEach(() => logIn("editor"));

  it("opens the function's first page in the function's own frame", async () => {
    const shown = await open(`/${key}`);
    expect(shown.name).toBe(feature.pages.find((page) => page.path === "")?.name);
    expect(shown.matched).toHaveLength(2);
    expect(document.title).toBe(feature.title);
  });

  it("goes back to that page when somebody may not see the one they ask for", async () => {
    for (const page of feature.pages.filter((p) => p.meta?.requiresAdmin)) {
      expect((await open(`/${key}/${page.path}`)).fullPath).toBe(`/${key}`);
    }
  });

  it("asks for a login first, and remembers where to go", async () => {
    logIn(null);
    expect(await open(`/${key}?a=1`)).toMatchObject({ name: "login", query: { redirect: `/${key}?a=1` } });
  });
});

it("says so when there is no such page", async () => {
  logIn("viewer");
  for (const address of ["/no-such-function", `/${features[0].key}/no/such/page`]) {
    expect(await open(address)).toMatchObject({ name: "not-found", fullPath: address });
    expect(document.title).toBe("the site");
  }
});
