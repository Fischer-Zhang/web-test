<script setup lang="ts">
import { computed } from "vue";

// A number box for tables and forms: the browser's own, dressed like
// el-input-number (see .plain-input in style.css). A table has hundreds of
// them, and Element Plus' takes several times as long to draw.
//
// It also leaves out two of its habits. The up/down keys and the mouse wheel
// don't change the number: whoever is used to Excel presses "down" to get to
// the next row, which would quietly turn 12 into 11. And nothing is rounded:
// the server says so when there are too many decimals.
defineProps<{ size?: "small" | "default"; label?: string }>();
const model = defineModel<number | null>({ required: true });

const number = computed<number | string | null>({
  get: () => model.value,
  // Blank, or something the browser can't read as a number, arrives as "".
  set: (typed) => {
    model.value = typeof typed === "number" ? typed : null;
  },
});

function leave(event: WheelEvent): void {
  (event.currentTarget as HTMLElement).blur();
}
</script>

<template>
  <input
    v-model.number="number"
    type="number"
    step="any"
    class="plain-input"
    :class="{ 'is-small is-centered': size === 'small' }"
    :aria-label="label"
    @keydown.up.prevent
    @keydown.down.prevent
    @wheel.passive="leave"
  >
</template>
