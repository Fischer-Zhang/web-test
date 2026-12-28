<script setup lang="ts">
import { cellHint } from "../utils/cellProblems";

// The frame around one input: orange when edited, red when the last save
// refused it, plain text for who may only look. The big tables have cells of
// their own that look the same (GridCell.vue, ToleranceCell.vue).
defineProps<{ editable: boolean; text: string; changed: boolean; before: string; problem: string }>();
</script>

<template>
  <span
    v-if="!editable"
    class="cell-text"
  >{{ text }}</span>
  <div
    v-else
    class="edit-cell"
    :class="{ 'is-changed': changed, 'is-wrong': problem }"
    :title="cellHint(problem, changed, before)"
  >
    <slot />
  </div>
</template>
