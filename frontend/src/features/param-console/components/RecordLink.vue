<script setup lang="ts">
import type { RouteLocationRaw } from "vue-router";

// A value in a report that leads to the page where it can be changed. Only its
// text where there is no such page, and on paper.
defineProps<{ to: RouteLocationRaw | null }>();
</script>

<template>
  <router-link
    v-if="to"
    class="link-more record-link"
    :to="to"
  >
    <slot />
  </router-link>
  <slot v-else />
</template>

<style scoped>
.record-link {
  font-size: inherit;
}

@media print {
  .record-link {
    color: inherit;
  }
}
</style>
