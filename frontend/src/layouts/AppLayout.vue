<script setup lang="ts">
import { computed } from "vue";
import { useRouter } from "vue-router";

import { useAuthStore } from "@/stores/auth";

const auth = useAuthStore();
const router = useRouter();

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

async function onLogout(): Promise<void> {
  await auth.logout();
  await router.replace({ name: "login" });
}
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <div class="app-header-left">
        <h1>預設值參數主控台</h1>
        <nav class="app-nav">
          <router-link
            to="/"
            exact-active-class="is-active"
          >主控台</router-link>
          <router-link
            to="/overview"
            active-class="is-active"
          >總覽</router-link>
          <router-link
            to="/steel-grades"
            active-class="is-active"
          >鋼種清單</router-link>
          <router-link
            to="/change-log"
            active-class="is-active"
          >修改紀錄</router-link>
          <router-link
            to="/grids"
            active-class="is-active"
          >通用表格</router-link>
        </nav>
      </div>
      <div class="app-header-user">
        <span>{{ auth.user?.display_name }}（{{ roleLabel }}）</span>
        <el-button
          size="small"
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
  background: #f2f4f6;
}
.app-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 24px;
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
}
.app-header-left {
  display: flex;
  align-items: center;
  gap: 24px;
}
.app-header h1 {
  font-size: 16px;
  margin: 0;
  white-space: nowrap;
}
.app-nav {
  display: flex;
  gap: 16px;
}
.app-nav a {
  color: #606266;
  text-decoration: none;
  font-size: 14px;
  padding: 4px 0;
  border-bottom: 2px solid transparent;
}
.app-nav a.is-active {
  color: #409eff;
  border-bottom-color: #409eff;
}
.app-header-user {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 14px;
  white-space: nowrap;
}
.app-content {
  padding: 24px;
}
</style>
