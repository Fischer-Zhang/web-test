<script setup lang="ts">
// Landing page right after login. Every "function" this system offers is
// listed here as a card; picking one hands off to that function's own
// routes/layout (e.g. /param-console uses AppLayout.vue and its own nav).
//
// Hardcoded for now -- there's exactly one function today. Worth revisiting
// as a database-driven list (same spirit as console_modules) once a second
// function actually exists and informs what "driven by config" should mean
// here; not before.
import UserMenu from "@/components/UserMenu.vue";

interface AppFunction {
  key: string;
  title: string;
  description: string;
  to: string;
}

const FUNCTIONS: AppFunction[] = [
  {
    key: "param-console",
    title: "預設值參數主控台",
    description: "鋼種、公差、退火條件等製程參數管理",
    to: "/param-console",
  },
];
</script>

<template>
  <div class="portal-shell">
    <header class="portal-header">
      <div class="brand">
        <h1>製程系統入口</h1>
      </div>
      <UserMenu />
    </header>
    <main class="portal-content">
      <p class="portal-hint">
        請選擇要使用的功能
      </p>
      <div class="function-grid">
        <router-link
          v-for="fn in FUNCTIONS"
          :key="fn.key"
          :to="fn.to"
          class="function-card"
        >
          <h2>{{ fn.title }}</h2>
          <p>{{ fn.description }}</p>
        </router-link>
      </div>
    </main>
  </div>
</template>

<style scoped>
.portal-shell {
  min-height: 100vh;
  background: var(--app-bg);
}
.portal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 56px;
  padding: 0 28px;
  background: var(--app-header-bg);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.18);
}
.brand h1 {
  font-size: 15px;
  font-weight: 600;
  letter-spacing: 0.3px;
  color: #fff;
  margin: 0;
  white-space: nowrap;
}
/* Same container as AppLayout's .app-content, so the cards start at the same
   left edge as the page content inside the console. */
.portal-content {
  max-width: 1400px;
  margin: 0 auto;
  padding: 40px 32px;
}
.portal-hint {
  margin: 0 0 24px;
  font-size: 15px;
  color: #5a6478;
}
.function-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 20px;
}
.function-card {
  display: block;
  background: #fff;
  border-radius: var(--app-card-radius);
  box-shadow: var(--app-card-shadow);
  padding: 24px;
  text-decoration: none;
  border-left: 3px solid var(--el-color-primary-light-5);
  transition:
    box-shadow 0.15s,
    transform 0.15s;
}
.function-card:hover {
  box-shadow:
    0 2px 4px rgba(16, 24, 40, 0.06),
    0 12px 24px rgba(16, 24, 40, 0.1);
  transform: translateY(-1px);
}
.function-card h2 {
  margin: 0 0 8px;
  font-size: 16px;
  font-weight: 600;
  color: #1a2433;
}
.function-card p {
  margin: 0;
  font-size: 13px;
  color: #8a94a6;
}
</style>
