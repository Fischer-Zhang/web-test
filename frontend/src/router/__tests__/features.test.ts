import { describe, expect, it } from "vitest";

import type { Feature } from "../feature";

// What keeps the functions of the site apart, so that the people who look
// after them don't have to know about each other's work.

const routers = import.meta.glob<{ default: Feature }>("../../features/*/router.ts", { eager: true });
const sources = import.meta.glob<string>(["../../**/*.{ts,vue}", "!../../**/*.d.ts"], {
  eager: true,
  query: "?raw",
  import: "default",
});

/** "/features/param-console/api.ts": where an import leads to, seen from src. */
const locate = (to: string, from: string): string =>
  to.startsWith("@/") ? to.slice(1) : new URL(to, `file://${from}`).pathname;
const here = "/router/__tests__/features.test.ts";
/** Undefined for what all functions share. */
const functionOf = (file: string): string | undefined => /^\/features\/([^/]+)\//.exec(file)?.[1];

describe("every folder in src/features is a function of the site", () => {
  const byFolder = Object.entries(routers).map(([file, module]) => [functionOf(locate(file, here))!, module.default]);

  it("which has a router.ts, or it would be missing without a word", () => {
    const folders = new Set(Object.keys(sources).flatMap((file) => functionOf(locate(file, here)) ?? []));
    expect(folders.size).toBeGreaterThan(0);
    expect(byFolder.map(([folder]) => folder).sort()).toEqual([...folders].sort());
  });

  it.each(byFolder as [string, Feature][])("%s: is named after its folder, and so are its pages", (folder, feature) => {
    expect(feature.key).toBe(folder);
    expect(folder).toMatch(/^[a-z][a-z0-9]*(-[a-z0-9]+)*$/);
    const names = feature.pages.flatMap((page) => page.name ?? []);
    expect(names.filter((name) => !name.startsWith(`${folder}.`))).toEqual([]);
    // Of two pages with the same name the router keeps one and says nothing.
    expect(names.filter((name, i) => names.indexOf(name) !== i)).toEqual([]);
    expect(feature.pages.filter((page) => page.path === "")).toHaveLength(1);
  });
});

it("no function uses another one's files, and shared code uses no function's", () => {
  const strays = Object.entries(sources).flatMap(([key, text]) => {
    const file = locate(key, here);
    return [...text.matchAll(/\b(?:from|import)\s*\(?\s*["']([^"']+)["']/g)]
      .map(([, to]) => locate(to, file))
      .filter((to) => functionOf(to) && functionOf(to) !== functionOf(file))
      .map((to) => `${file} uses ${to}`);
  });
  expect(strays).toEqual([]);
});
