<script setup lang="ts">
import { formatDateTime } from "@/utils/format";

// When a record was last changed, leading to the list of all its changes.
defineProps<{ table: string; recordKey: string; at?: string | null }>();
</script>

<template>
  <router-link
    class="history-link nowrap"
    :to="{ name: 'param-console.change-log', query: { table, key: recordKey } }"
    title="看這一筆的修改紀錄"
  >
    {{ formatDateTime(at, "修改紀錄") }}
  </router-link>
</template>

<style scoped>
.history-link {
  color: inherit;
  text-decoration: underline dotted #a8b3c7;
  text-underline-offset: 3px;
}
.history-link:hover {
  color: var(--el-color-primary);
  text-decoration-style: solid;
}
</style>
