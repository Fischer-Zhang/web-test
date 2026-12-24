import { createRouter, createWebHistory } from "vue-router";

import { useAuthStore } from "@/stores/auth";

import { explainFailedPageLoads } from "./failedPageLoads";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/login",
      name: "login",
      component: () => import("@/pages/LoginView.vue"),
      meta: { public: true },
    },
    {
      path: "/",
      name: "portal",
      component: () => import("@/pages/PortalView.vue"),
    },
    {
      path: "/param-console",
      component: () => import("@/layouts/AppLayout.vue"),
      children: [
        { path: "", name: "dashboard", component: () => import("@/pages/DashboardView.vue") },
        { path: "lookup", name: "default-lookup", component: () => import("@/pages/DefaultLookupView.vue") },
        { path: "overview", name: "overview", component: () => import("@/pages/OverviewView.vue") },
        {
          path: "steel-grades",
          name: "steel-grades",
          component: () => import("@/pages/SteelGradesListView.vue"),
        },
        {
          path: "steel-grades/new",
          name: "steel-grade-new",
          component: () => import("@/pages/SteelGradeEditView.vue"),
        },
        {
          path: "steel-grades/:id",
          name: "steel-grade-edit",
          component: () => import("@/pages/SteelGradeEditView.vue"),
        },
        {
          path: "tolerances",
          name: "tolerances",
          component: () => import("@/pages/ToleranceView.vue"),
        },
        {
          path: "furnace-groups",
          name: "furnace-groups",
          component: () => import("@/pages/FurnaceGroupingView.vue"),
        },
        {
          path: "anneal-report",
          name: "anneal-report",
          component: () => import("@/pages/AnnealReportView.vue"),
        },
        {
          path: "change-log",
          name: "change-log",
          component: () => import("@/pages/ChangeLogView.vue"),
        },
        { path: "items", name: "prop-catalog", component: () => import("@/pages/PropCatalogView.vue") },
        // Used to be a list of the tables that are now in the menu.
        { path: "grids", redirect: { name: "dashboard" } },
        {
          path: "grids/:code",
          name: "grid-detail",
          component: () => import("@/pages/DynamicGridView.vue"),
        },
        {
          path: "admin/users",
          name: "admin-users",
          component: () => import("@/pages/AdminUsersView.vue"),
          meta: { requiresAdmin: true },
        },
      ],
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
    return { name: "dashboard" };
  }
  return true;
});

export default router;
