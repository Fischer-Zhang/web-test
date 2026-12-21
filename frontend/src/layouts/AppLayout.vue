<script setup lang="ts">
import { computed } from "vue";

import UserMenu from "@/components/UserMenu.vue";
import { useAuthStore } from "@/stores/auth";

const auth = useAuthStore();

const BASE_NAV_ITEMS = [
  { to: "/param-console", label: "主控台", exact: true },
  { to: "/param-console/overview", label: "總覽", exact: false },
  { to: "/param-console/steel-grades", label: "鋼種清單", exact: false },
  { to: "/param-console/tolerances", label: "公差清單", exact: false },
  { to: "/param-console/furnace-groups", label: "併爐分組", exact: false },
  { to: "/param-console/anneal-report", label: "退火規範", exact: false },
  { to: "/param-console/change-log", label: "修改紀錄", exact: false },
  { to: "/param-console/grids", label: "通用表格", exact: false },
];

const NAV_ITEMS = computed(() =>
  auth.user?.role === "admin"
    ? [...BASE_NAV_ITEMS, { to: "/param-console/admin/users", label: "使用者管理", exact: false }]
    : BASE_NAV_ITEMS,
);
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <div class="app-header-left">
        <router-link
          to="/"
          class="brand"
        >
          <h1>預設值參數主控台</h1>
        </router-link>
        <nav class="app-nav">
          <router-link
            v-for="item in NAV_ITEMS"
            :key="item.to"
            :to="item.to"
            :active-class="item.exact ? '' : 'is-active'"
            :exact-active-class="item.exact ? 'is-active' : ''"
          >
            {{ item.label }}
          </router-link>
        </nav>
      </div>
      <UserMenu />
    </header>
    <main class="app-content">
      <router-view />
    </main>
  </div>
</template>

<style scoped>
.app-shell {
  min-height: 100vh;
  background: var(--app-bg);
}
.app-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 56px;
  padding: 0 28px;
  background: var(--app-header-bg);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.18);
  position: sticky;
  top: 0;
  z-index: 10;
}
.app-header-left {
  display: flex;
  align-items: center;
  gap: 36px;
  height: 100%;
  /* Let the nav shrink (and scroll) instead of pushing the user menu off
     screen or squeezing the labels into one character per line. */
  min-width: 0;
  flex: 1 1 auto;
}
.brand {
  text-decoration: none;
  flex-shrink: 0;
}
.brand h1 {
  font-size: 15px;
  font-weight: 600;
  letter-spacing: 0.3px;
  color: #fff;
  margin: 0;
  white-space: nowrap;
}
.app-nav {
  display: flex;
  gap: 4px;
  height: 100%;
  min-width: 0;
  overflow-x: auto;
  scrollbar-width: none;
}
.app-nav::-webkit-scrollbar {
  display: none;
}
.app-nav a {
  display: flex;
  align-items: center;
  flex-shrink: 0;
  white-space: nowrap;
  height: 100%;
  padding: 0 14px;
  color: var(--app-header-text-dim);
  text-decoration: none;
  font-size: 13.5px;
  font-weight: 500;
  border-bottom: 2px solid transparent;
  transition:
    color 0.15s,
    background-color 0.15s,
    border-color 0.15s;
}
.app-nav a:hover {
  color: #fff;
}
.app-nav a.is-active {
  color: #fff;
  background: rgba(255, 255, 255, 0.05);
  border-bottom-color: var(--el-color-primary-light-3);
}
.app-content {
  max-width: 1400px;
  margin: 0 auto;
  padding: 28px 32px;
}
@media (max-width: 1200px) {
  .app-header {
    padding: 0 16px;
  }
  .app-header-left {
    gap: 20px;
  }
  .app-nav a {
    padding: 0 10px;
  }
  .app-content {
    padding: 24px 20px;
  }
}
</style>
