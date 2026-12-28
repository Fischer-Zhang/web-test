import { defineFeature } from "@/router/feature";

export default defineFeature({
  key: "param-console",
  title: "預設值參數主控台",
  description: "鋼種、公差、退火條件等製程參數管理",
  layout: () => import("./ConsoleLayout.vue"),
  pages: [
    { path: "", name: "param-console.dashboard", component: () => import("./pages/DashboardView.vue") },
    { path: "lookup", name: "param-console.default-lookup", component: () => import("./pages/DefaultLookupView.vue") },
    { path: "overview", name: "param-console.overview", component: () => import("./pages/OverviewView.vue") },
    {
      path: "steel-grades",
      name: "param-console.steel-grades",
      component: () => import("./pages/SteelGradesListView.vue"),
    },
    {
      path: "steel-grades/new",
      name: "param-console.steel-grade-new",
      component: () => import("./pages/SteelGradeEditView.vue"),
    },
    {
      path: "steel-grades/:id",
      name: "param-console.steel-grade-edit",
      component: () => import("./pages/SteelGradeEditView.vue"),
    },
    {
      path: "tolerances",
      name: "param-console.tolerances",
      component: () => import("./pages/ToleranceView.vue"),
    },
    {
      path: "furnace-groups",
      name: "param-console.furnace-groups",
      component: () => import("./pages/FurnaceGroupingView.vue"),
    },
    {
      path: "anneal-report",
      name: "param-console.anneal-report",
      component: () => import("./pages/AnnealReportView.vue"),
    },
    {
      path: "change-log",
      name: "param-console.change-log",
      component: () => import("./pages/ChangeLogView.vue"),
    },
    { path: "items", name: "param-console.prop-catalog", component: () => import("./pages/PropCatalogView.vue") },
    // Used to be a list of the tables that are now in the menu.
    { path: "grids", redirect: { name: "param-console.dashboard" } },
    {
      path: "grids/:code",
      name: "param-console.grid-detail",
      component: () => import("./pages/DynamicGridView.vue"),
    },
    {
      path: "admin/users",
      name: "param-console.admin-users",
      component: () => import("@/pages/AdminUsersView.vue"),
      meta: { requiresAdmin: true },
    },
  ],
});
