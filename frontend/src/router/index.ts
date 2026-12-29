import { createRouter, createWebHistory } from "vue-router";

import { SITE_NAME } from "@/site";
import { useAuthStore } from "@/stores/auth";

import { explainFailedPageLoads } from "./failedPageLoads";
import { featureRoutes } from "./features";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/login",
      name: "login",
      component: () => import("@/pages/LoginView.vue"),
      meta: { public: true },
    },
    // The site's own pages. Everything else belongs to one of its functions.
    {
      path: "/",
      component: () => import("@/layouts/AppLayout.vue"),
      children: [
        { path: "", name: "portal", component: () => import("@/pages/PortalView.vue") },
        {
          path: "admin/users",
          name: "admin-users",
          component: () => import("@/pages/AdminUsersView.vue"),
          meta: { title: "使用者管理", requiresAdmin: true },
        },
      ],
    },
    ...featureRoutes,
    {
      path: "/:address(.*)*",
      name: "not-found",
      component: () => import("@/pages/NotFoundView.vue"),
    },
  ],
});

explainFailedPageLoads(router);

router.beforeEach(async (to) => {
  const auth = useAuthStore();
  // Not again on the way to the login page when the server just couldn't be
  // asked: that page shows why and offers to retry.
  if (!auth.initialized && !(to.name === "login" && auth.startProblem)) {
    await auth.fetchMe();
  }
  if (!to.meta.public && !auth.user) {
    return { name: "login", query: { redirect: to.fullPath } };
  }
  if (to.name === "login" && auth.user) {
    return { name: "portal" };
  }
  if (to.meta.requiresAdmin && auth.user?.role !== "admin") {
    return to.meta.home ?? { name: "portal" };
  }
  return true;
});

// The browser tab is named after the function that is open, or else the site.
router.afterEach((to) => {
  document.title = to.meta.title ?? SITE_NAME;
});

export default router;
