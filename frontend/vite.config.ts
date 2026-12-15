import { fileURLToPath, URL } from "node:url";

import vue from "@vitejs/plugin-vue";
import AutoImport from "unplugin-auto-import/vite";
import { ElementPlusResolver } from "unplugin-vue-components/resolvers";
import Components from "unplugin-vue-components/vite";
import { defineConfig } from "vite";

// Local dev only: the backend runs separately (uvicorn on :8000). The dev
// server proxies /api/* to it so the browser only ever talks to one origin
// (http://localhost:5173) -- no CORS needed in dev, same as in production
// where Caddy does the equivalent same-origin proxying (see deploy/Caddyfile).
export default defineConfig({
  plugins: [
    vue(),
    // Per-component Element Plus imports (+ matching CSS), instead of the
    // `app.use(ElementPlus)` global registration that pulls in and ships
    // every component regardless of whether a page uses it. Matters more
    // with each later phase as more pages/components are added.
    AutoImport({
      resolvers: [ElementPlusResolver()],
      dts: "src/auto-imports.d.ts",
    }),
    Components({
      resolvers: [ElementPlusResolver()],
      dts: "src/components.d.ts",
    }),
  ],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: false,
      },
    },
  },
});
