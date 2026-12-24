<script setup lang="ts">
// A text box that suggests what is already in use. Not an el-select with
// allow-create: that one drops what was typed unless it is confirmed with
// Enter, so tabbing on to the next box silently kept the old value.
const props = defineProps<{ options: string[] }>();
const model = defineModel<string | null>({ required: true });

function suggest(typed: string, show: (items: { value: string }[]) => void): void {
  const wanted = typed.trim().toLowerCase();
  // With one of them already filled in, opening the list should offer the others.
  const known = props.options.some((o) => o.toLowerCase() === wanted);
  const matching = known ? props.options : props.options.filter((o) => o.toLowerCase().includes(wanted));
  show(matching.map((value) => ({ value })));
}
</script>

<template>
  <el-autocomplete
    :model-value="model ?? ''"
    :fetch-suggestions="suggest"
    :debounce="0"
    @update:model-value="model = String($event)"
  />
</template>
