<script setup lang="ts">
import { type LabelledValue, shown } from "../utils/defaultLookup";

// One record, read rather than edited: every value under its label.
defineProps<{ items: LabelledValue[] }>();
</script>

<template>
  <dl class="value-list">
    <div
      v-for="item in items"
      :key="item.label"
    >
      <dt>{{ item.label }}</dt>
      <dd>{{ shown(item.value) }}</dd>
    </div>
  </dl>
</template>

<style scoped>
.value-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(130px, 1fr));
  gap: 12px 16px;
  margin: 0;
}
dt {
  color: #8a94a6;
  font-size: 12px;
}
dd {
  margin: 2px 0 0;
  color: #1f2d3d;
  font-size: 14px;
  font-weight: 600;
  overflow-wrap: anywhere;
}
</style>
