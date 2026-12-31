import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath, URL } from "node:url";

import { expect, it } from "vitest";

// What changes at which width is described at the top of style.css.
const WIDTHS = [1200, 1024, 640];

// Read from the disk: Vitest gives the text of a .css file as "", ?raw or not.
const src = fileURLToPath(new URL("..", import.meta.url));
const files = readdirSync(src, { recursive: true, encoding: "utf8" }).filter((file) => /\.(css|vue)$/.test(file));

it("the layout changes at the same window widths on every page", () => {
  const queries = files.flatMap((file) =>
    [...readFileSync(src + file, "utf8").matchAll(/@media[^{]+/g)].map(([query]) => `${file}: ${query.trim()}`),
  );
  expect(queries.length).toBeGreaterThan(0);

  // Written in one way only: with min-width or "<=" next to it, two rules could
  // both apply at the same width, or neither.
  const known = new RegExp(`\\(max-width: (${WIDTHS.join("|")})px\\)`, "g");
  expect(queries.filter((query) => query.replace(known, "").includes("width"))).toEqual([]);
});
