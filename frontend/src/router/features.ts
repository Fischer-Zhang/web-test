import type { RouteRecordRaw } from "vue-router";

import type { Feature } from "./feature";

// Found by itself: a new function is a new folder in src/features, and there
// is no list here to add it to. People who work on different functions never
// have to change the same file.
const files = import.meta.glob<{ default: Feature }>("../features/*/router.ts", { eager: true });

export const features = Object.values(files).map((file) => file.default);

export const featureRoutes = features.map(
  ({ key, title, layout, pages }): RouteRecordRaw => ({
    path: `/${key}`,
    component: layout,
    meta: { title, home: `/${key}` },
    children: pages as RouteRecordRaw[],
  }),
);
