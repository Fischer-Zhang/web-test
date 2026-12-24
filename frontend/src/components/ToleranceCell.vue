<script setup lang="ts">
import { computed } from "vue";

import NumberInput from "@/components/NumberInput.vue";
import { cellHint, cellProblem, type CellProblems } from "@/utils/cellProblems";
import { cellValue, isCellChanged, isTextColumn, setCellValue, type ToleranceRow } from "@/utils/toleranceRows";

// One cell of the tolerance table; a component of its own, with a plain input,
// for the same reasons as GridCell.vue.
const props = defineProps<{
  row: ToleranceRow;
  /** "code", "size_gt", "冷抽中間品.tol_minus", ... */
  column: string;
  label: string;
  editable: boolean;
  /** What the last save had to say about the cells. */
  problems: CellProblems;
}>();

const textOf = (value: string | number | null): string => String(value ?? "");

const text = computed({
  get: () => textOf(cellValue(props.row, props.column)),
  set: (v) => setCellValue(props.row, props.column, v),
});
const number = computed({
  get: () => cellValue(props.row, props.column) as number | null,
  set: (v) => setCellValue(props.row, props.column, v),
});

const changed = computed(() => isCellChanged(props.row, props.column));
const problem = computed(() => cellProblem(props.problems, props.row.uid, props.column, number.value));
const hint = computed(() => {
  const { loaded } = props.row;
  return cellHint(problem.value, changed.value, loaded ? textOf(cellValue(loaded, props.column)) : "");
});
</script>

<template>
  <span
    v-if="!editable || row.deleted"
    class="cell-text"
  >{{ text }}</span>
  <div
    v-else
    class="edit-cell"
    :class="{ 'is-changed': changed, 'is-wrong': problem }"
    :title="hint"
  >
    <input
      v-if="isTextColumn(column)"
      v-model="text"
      class="plain-input is-small"
      :aria-label="label"
    >
    <NumberInput
      v-else
      v-model="number"
      size="small"
      :label="label"
    />
  </div>
</template>
