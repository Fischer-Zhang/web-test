<script setup lang="ts">
import { ref, useTemplateRef } from "vue";

import type { NavGroup } from "@/utils/navigation";

// One group of the menu. Real links, so that a page can be opened in a second
// tab; opens on hovering, on a tap and from the keyboard.
defineProps<{ group: NavGroup; current: boolean }>();

const open = ref(false);
const root = useTemplateRef("root");
const button = useTemplateRef("button");

function onFocusOut(event: FocusEvent): void {
  if (!root.value?.contains(event.relatedTarget as Node | null)) open.value = false;
}

function onEscape(): void {
  open.value = false;
  button.value?.focus();
}
</script>

<template>
  <div
    ref="root"
    class="nav-group"
    @mouseenter="open = true"
    @mouseleave="open = false"
    @focusout="onFocusOut"
    @keydown.esc="onEscape"
  >
    <button
      ref="button"
      type="button"
      class="nav-item"
      :class="{ 'is-active': current }"
      :aria-expanded="open"
      @click="open = true"
    >
      {{ group.label }}
      <span
        class="nav-arrow"
        aria-hidden="true"
      />
    </button>
    <div
      v-show="open"
      class="nav-menu"
    >
      <router-link
        v-for="link in group.links"
        :key="link.to"
        :to="link.to"
        active-class="is-active"
        @click="open = false"
      >
        {{ link.label }}
      </router-link>
    </div>
  </div>
</template>

<style scoped>
.nav-group {
  position: relative;
  height: 100%;
}
.nav-arrow {
  width: 0;
  height: 0;
  margin-left: 6px;
  border: 4px solid transparent;
  border-top-color: currentColor;
  border-bottom-width: 0;
  opacity: 0.7;
}
.nav-menu {
  position: absolute;
  top: 100%;
  left: 0;
  z-index: 20;
  min-width: 150px;
  padding: 6px;
  background: #fff;
  border-radius: 0 0 8px 8px;
  box-shadow: 0 8px 24px rgba(16, 24, 40, 0.18);
}
.nav-menu a {
  display: block;
  padding: 8px 12px;
  border-radius: 6px;
  color: #33415c;
  font-size: 13.5px;
  text-decoration: none;
  white-space: nowrap;
}
.nav-menu a:hover,
.nav-menu a:focus-visible {
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
}
.nav-menu a.is-active {
  color: var(--el-color-primary);
  font-weight: 600;
}
</style>
