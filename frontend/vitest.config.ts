import { fileURLToPath, URL } from "node:url";

import { defineConfig } from "vitest/config";

// Separate from vite.config.ts on purpose: these are plain unit tests (Pinia
// store logic, later plain TS helpers) that don't need a DOM, Element Plus,
// or the auto-import plugins. Component-mounting tests (once DynamicGridView
// exists in Phase 3) can get their own config with environment: "jsdom" then.
export default defineConfig({
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  test: {
    environment: "node",
    include: ["src/**/*.test.ts"],
  },
});
