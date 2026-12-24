<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";

import NumberInput from "@/components/NumberInput.vue";
import type { ToleranceRow } from "@/utils/toleranceRows";
import {
  codeProblem,
  describeRange,
  listGroups,
  planSplit,
  type SplitPlan,
  suggestCode,
} from "@/utils/toleranceSplit";

// 插入分段點: the user gives one number, planSplit() finds the segment that
// contains it. This only decides what to do; the page changes its rows, and
// 儲存變更 stores them.
const props = defineProps<{ rows: ToleranceRow[] }>();
const emit = defineEmits<{ confirm: [target: ToleranceRow, plan: SplitPlan, code: string] }>();
const open = defineModel<boolean>("open", { required: true });

const form = reactive<{ shape: string; shape_param: string; at: number | null; code: string }>({
  shape: "",
  shape_param: "",
  at: null,
  code: "",
});
// Once the user types their own code, stop overwriting it with suggestions.
const codeEdited = ref(false);

const live = computed(() => props.rows.filter((r) => !r.deleted));
const groups = computed(() => listGroups(live.value));
const shapeOptions = computed(() => [...new Set(groups.value.map((g) => g.shape))]);
const paramOptions = computed(() => groups.value.filter((g) => g.shape === form.shape).map((g) => g.shape_param));
const plan = computed(() => planSplit(live.value, form.shape, form.shape_param, form.at));
// Codes of segments that are about to be deleted count as taken: the change
// log would otherwise use one code for two different segments.
const codeError = computed(() => codeProblem(form.code, props.rows));
const planError = computed(() => (form.at === null || plan.value.ok ? "" : plan.value.message));
const canConfirm = computed(() => plan.value.ok && codeError.value === null);

function suggest(): void {
  if (!codeEdited.value) form.code = suggestCode(props.rows, form.shape, form.shape_param);
}

watch(open, (isOpen) => {
  if (!isOpen) return;
  const first = groups.value[0];
  form.shape = first?.shape ?? "";
  form.shape_param = first?.shape_param ?? "";
  form.at = null;
  codeEdited.value = false;
  suggest();
});
watch(
  () => form.shape,
  () => {
    if (!paramOptions.value.includes(form.shape_param)) form.shape_param = paramOptions.value[0] ?? "";
  },
);
watch([() => form.shape, () => form.shape_param], suggest);

// Wired to Enter with `.prevent` on purpose: closing the dialog hands focus back
// to the 插入分段點 button *before* the same keystroke's keypress fires, which
// would "press" that button and pop the dialog straight back open.
function onConfirm(): void {
  if (!plan.value.ok || !canConfirm.value) return;
  open.value = false;
  emit("confirm", live.value[plan.value.index], plan.value, form.code.trim());
}
</script>

<template>
  <el-dialog
    v-model="open"
    title="插入分段點"
    width="520px"
  >
    <p class="dialog-help">
      輸入一個尺寸數值，系統會找到包含它的那一段，並在這個數值把它切成兩段，其他段都不動。
      尺寸範圍是「下界 &lt; 尺寸 ≤ 上界」，所以這個數值本身算在下面那一段。
    </p>
    <el-form
      label-width="80px"
      @submit.prevent
    >
      <el-form-item label="形狀">
        <el-select v-model="form.shape">
          <el-option
            v-for="s in shapeOptions"
            :key="s"
            :label="s"
            :value="s"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="參數">
        <el-select v-model="form.shape_param">
          <el-option
            v-for="p in paramOptions"
            :key="p"
            :label="p"
            :value="p"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="分段點">
        <NumberInput
          v-model="form.at"
          @keydown.enter.prevent="onConfirm"
        />
      </el-form-item>
      <el-form-item
        label="新段代碼"
        :error="codeError ?? ''"
      >
        <el-input
          v-model="form.code"
          @input="codeEdited = true"
          @keydown.enter.prevent="onConfirm"
        />
      </el-form-item>
    </el-form>

    <el-alert
      v-if="planError"
      type="warning"
      show-icon
      :closable="false"
      :title="planError"
    />
    <div
      v-else-if="plan.ok"
      class="preview"
    >
      <div>
        <span class="tag">原本</span>
        {{ plan.code }}：{{ describeRange(plan.original) }}
      </div>
      <div>
        <span class="tag tag-cut">切成</span>
        {{ plan.code }}：{{ describeRange(plan.lower) }}
      </div>
      <div>
        <span class="tag tag-new">新段</span>
        {{ form.code.trim() || "（未填代碼）" }}：{{ describeRange(plan.upper) }}
        <span class="note">公差值先沿用 {{ plan.code }}</span>
      </div>
    </div>
    <p
      v-else
      class="dialog-help"
    >
      輸入分段點後，這裡會顯示切開的結果。
    </p>

    <template #footer>
      <el-button @click="open = false">
        取消
      </el-button>
      <el-button
        type="primary"
        :disabled="!canConfirm"
        @click="onConfirm"
      >
        插入
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.preview {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 12px 14px;
  border-radius: var(--el-border-radius-base);
  background: #f7f8fb;
  font-size: 14px;
}
.tag {
  display: inline-block;
  min-width: 40px;
  margin-right: 6px;
  padding: 0 6px;
  border-radius: 4px;
  background: #e6e9f0;
  color: #5a6478;
  font-size: 12px;
  text-align: center;
}
.tag-cut {
  background: var(--el-color-warning-light-8);
  color: var(--el-color-warning-dark-2);
}
.tag-new {
  background: var(--el-color-success-light-8);
  color: var(--el-color-success-dark-2);
}
.note {
  margin-left: 8px;
  color: #8a94a6;
  font-size: 12px;
}
</style>
