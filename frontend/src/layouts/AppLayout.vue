<script setup lang="ts">
import { computed } from "vue";
import { useRouter } from "vue-router";

import { useAuthStore } from "@/stores/auth";

const auth = useAuthStore();
const router = useRouter();

const BASE_NAV_ITEMS = [
  { to: "/", label: "主控台", exact: true },
  { to: "/overview", label: "總覽", exact: false },
  { to: "/steel-grades", label: "鋼種清單", exact: false },
  { to: "/tolerances", label: "公差清單", exact: false },
  { to: "/furnace-groups", label: "併爐分組", exact: false },
  { to: "/anneal-report", label: "退火規範", exact: false },
  { to: "/change-log", label: "修改紀錄", exact: false },
  { to: "/grids", label: "通用表格", exact: false },
];

const NAV_ITEMS = computed(() =>
  auth.user?.role === "admin"
    ? [...BASE_NAV_ITEMS, { to: "/admin/users", label: "使用者管理", exact: false }]
    : BASE_NAV_ITEMS,
);

const roleLabel = computed(() => {
  switch (auth.user?.role) {
    case "admin":
      return "管理員";
    case "editor":
      return "編輯";
    case "viewer":
      return "檢視";
    default:
      return "";
  }
});

const roleTagType = computed<"warning" | "primary" | "info">(() => {
  switch (auth.user?.role) {
    case "admin":
      return "warning";
    case "editor":
      return "primary";
    default:
      return "info";
  }
});

const userInitial = computed(() => auth.user?.display_name?.trim().charAt(0) ?? "?");

async function onLogout(): Promise<void> {
  await auth.logout();
  await router.replace({ name: "login" });
}
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <div class="app-header-left">
        <div class="brand">
          <h1>預設值參數主控台</h1>
        </div>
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
      <div class="app-header-user">
        <span class="user-chip">
          <span class="user-avatar">{{ userInitial }}</span>
          <span class="user-name">{{ auth.user?.display_name }}</span>
          <el-tag
            size="small"
            effect="dark"
            :type="roleTagType"
          >
            {{ roleLabel }}
          </el-tag>
        </span>
        <el-button
          size="small"
          text
          @click="onLogout"
        >
          登出
        </el-button>
      </div>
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
}
.app-nav a {
  display: flex;
  align-items: center;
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
.app-header-user {
  display: flex;
  align-items: center;
  gap: 14px;
  white-space: nowrap;
}
.user-chip {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--app-header-text);
}
.user-avatar {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: var(--el-color-primary-light-3);
  color: #15233c;
  font-size: 12px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.app-header-user :deep(.el-button.is-text) {
  color: var(--app-header-text-dim);
}
.app-header-user :deep(.el-button.is-text:hover) {
  color: #fff;
  background: rgba(255, 255, 255, 0.08);
}
.app-content {
  max-width: 1400px;
  margin: 0 auto;
  padding: 28px 32px;
}
</style>
