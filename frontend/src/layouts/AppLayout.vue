<script setup lang="ts">
import { useRoute } from "vue-router";

import NavMenu from "@/components/NavMenu.vue";
import UserMenu from "@/components/UserMenu.vue";
import { SITE_NAME } from "@/site";
import { isCurrent, type NavEntry } from "@/utils/menu";

// The frame around every page: the site's own ones, which have no menu, and
// those of the functions. What is in the menu comes from the function's own
// layout (e.g. features/param-console/ConsoleLayout.vue).
defineProps<{ entries?: NavEntry[] }>();

const route = useRoute();
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <div class="app-header-left">
        <!-- Where one is, and the way back: the site, then the function. -->
        <h1 class="brand">
          <router-link to="/">
            {{ SITE_NAME }}
          </router-link>
          <router-link
            v-if="route.meta.home"
            :to="route.meta.home"
          >
            {{ route.meta.title }}
          </router-link>
        </h1>
        <nav
          v-if="entries"
          class="app-nav"
        >
          <template
            v-for="entry in entries"
            :key="entry.label"
          >
            <NavMenu
              v-if="'links' in entry"
              :group="entry"
              :current="isCurrent(entry, route.path)"
            />
            <router-link
              v-else
              :to="entry.to"
              class="nav-item"
              :class="{ 'is-active': isCurrent(entry, route.path) }"
            >
              {{ entry.label }}
            </router-link>
          </template>
        </nav>
      </div>
      <UserMenu />
    </header>
    <main class="app-content">
      <!-- Keyed by address: one table to the next, or a new steel grade to the
           saved one, is a fresh page instead of an old one to be reset. -->
      <router-view v-slot="{ Component, route: shown }">
        <component
          :is="Component"
          :key="shown.path"
        />
      </router-view>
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
  /* Let the nav wrap instead of pushing the user menu off screen. */
  min-width: 0;
  flex: 1 1 auto;
}
.brand {
  display: flex;
  flex-wrap: wrap;
  flex-shrink: 0;
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  letter-spacing: 0.3px;
}
.brand a {
  color: #fff;
  text-decoration: none;
  white-space: nowrap;
}
.brand a:not(:last-child) {
  color: var(--app-header-text-dim);
  font-weight: 500;
}
.brand a:not(:last-child):hover {
  color: #fff;
}
.brand a + a::before {
  content: "›";
  margin: 0 10px;
  color: var(--app-header-text-dim);
  font-weight: 400;
}
.app-nav {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  height: 100%;
  min-width: 0;
}
/* Links, and the buttons that open a group (NavMenu.vue). */
.app-nav :deep(.nav-item) {
  display: flex;
  align-items: center;
  height: 100%;
  min-height: 40px;
  padding: 0 14px;
  border: 0;
  border-bottom: 2px solid transparent;
  background: none;
  color: var(--app-header-text-dim);
  font: inherit;
  font-size: 13.5px;
  font-weight: 500;
  text-decoration: none;
  white-space: nowrap;
  cursor: pointer;
  transition:
    color 0.15s,
    background-color 0.15s,
    border-color 0.15s;
}
.app-nav :deep(.nav-item:hover) {
  color: #fff;
}
.app-nav :deep(.nav-item.is-active) {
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
  .app-nav :deep(.nav-item) {
    padding: 0 10px;
  }
  .app-content {
    padding: 24px 20px;
  }
}
@media print {
  .app-content {
    max-width: none;
    padding: 0;
  }
}
/* No room for one line: the menu goes below the title. */
@media (max-width: 1024px) {
  .app-header,
  .app-header-left {
    height: auto;
  }
  .app-header {
    padding: 8px 16px;
  }
  .app-header-left {
    flex-wrap: wrap;
    gap: 0 20px;
  }
  .brand {
    flex-shrink: 1;
  }
}
</style>
