<script setup lang="ts">
import { computed } from "vue";

import type { GridFieldSchema } from "@/types/api";
import { cellHint, cellProblem, type CellProblems } from "@/utils/cellProblems";
import { formatDateTime } from "@/utils/format";
import { cellText, type GridRow, isChanged } from "@/utils/gridRows";

// One cell of the generic table. A component of its own so that typing only
// redraws this cell: anything read inside el-table's slot makes the whole
// table depend on it. And plain inputs, not Element Plus' (which they are
// dressed like, see .plain-input in style.css): with 600 el-selects the
// longest table took five seconds to open.
const props = defineProps<{
  field: GridFieldSchema;
  row: GridRow;
  editable: boolean;
  /** What the last save had to say about the cells. */
  problems: CellProblems;
}>();
const emit = defineEmits<{ edited: [] }>();

const column = computed(() => props.field.column_name);

const value = computed({
  get: () => cellText(props.row.values[column.value]),
  // The row is the page's own editing copy, handed down to be edited in place.
  set: (v) => {
    // eslint-disable-next-line vue/no-mutating-props
    props.row.values[column.value] = v;
    emit("edited");
  },
});

const shown = computed(() => (column.value.endsWith("_at") ? formatDateTime(value.value) : value.value));
const changed = computed(() => isChanged(props.field, props.row));
const problem = computed(() =>
  cellProblem(props.problems, props.row.uid, column.value, props.row.values[column.value]),
);
const hint = computed(() => cellHint(problem.value, changed.value, cellText(props.row.loaded?.[column.value])));

const options = computed(() => {
  const { data_type, list_values, is_required } = props.field;
  if (data_type === "A") return ["啟用", "停用"];
  if (!list_values) return null;
  // The stored value stays on offer even if it is no longer in the list.
  const stored = cellText(props.row.loaded?.[column.value]);
  const all = stored && !list_values.includes(stored) ? [stored, ...list_values] : list_values;
  return is_required && stored ? all : ["", ...all];
});
</script>

<template>
  <span
    v-if="!editable"
    class="cell-text"
  >{{ shown }}</span>
  <div
    v-else
    class="edit-cell"
    :class="{ 'is-changed': changed, 'is-wrong': problem }"
    :title="hint"
  >
    <select
      v-if="options"
      v-model="value"
      class="plain-input is-small"
      :aria-label="field.label"
    >
      <option
        v-for="o in options"
        :key="o"
        :value="o"
      >
        {{ o }}
      </option>
    </select>
    <input
      v-else
      v-model="value"
      class="plain-input is-small"
      :aria-label="field.label"
    >
  </div>
</template>
