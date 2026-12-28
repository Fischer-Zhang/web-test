<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { groupLabel, type ToleranceRow, toleranceText } from "../utils/toleranceRows";
import { describeRange, type MergeOption, planMerge, rangeOf } from "../utils/toleranceSplit";

// 合併: joins `target` with a segment right next to it. The two are shown side
// by side, because only one set of tolerances survives -- picking it is the
// whole decision. Like the split dialog, this only decides; the page does it.
const props = defineProps<{ rows: ToleranceRow[]; target: ToleranceRow | null; states: string[] }>();
const emit = defineEmits<{
  confirm: [option: MergeOption<ToleranceRow>, keep: ToleranceRow];
  close: [];
}>();

const options = computed(() => {
  const { target } = props;
  return target
    ? planMerge(
        props.rows.filter((r) => !r.deleted),
        target,
      )
    : [];
});
const picked = ref(0);
const keepUid = ref<number | null>(null);

watch(
  () => props.target,
  (target) => {
    picked.value = 0;
    keepUid.value = target?.uid ?? null;
  },
);

const option = computed(() => options.value[picked.value]);
const pair = computed(() => (option.value ? [option.value.lower, option.value.upper] : []));
// Switching to the other neighbour may drop the one that was to be kept.
const keep = computed(() => pair.value.find((r) => r.uid === keepUid.value) ?? props.target);
const drop = computed(() => pair.value.find((r) => r.uid !== keep.value?.uid));

const nameOf = (row: ToleranceRow): string => row.code.trim() || "（未填代碼）";
const sizesOf = (row: ToleranceRow): string => {
  const range = rangeOf(row);
  return range ? describeRange(range) : "";
};

const comparison = computed(() =>
  props.states.map((state) => {
    const [lower, upper] = pair.value.map((r) => toleranceText(r.cells[state]));
    return { state, lower, upper, differs: lower !== upper };
  }),
);

function onConfirm(): void {
  if (option.value && keep.value) emit("confirm", option.value, keep.value);
}
</script>

<template>
  <el-dialog
    :model-value="target !== null"
    title="合併公差段"
    width="600px"
    @close="$emit('close')"
  >
    <el-alert
      v-if="!option || !target"
      type="warning"
      show-icon
      :closable="false"
      title="這一段的上下都沒有相鄰的公差段，不能合併"
    >
      同一組（形狀＋參數）裡，尺寸剛好接在一起的兩段才能合併；中間有空隙的，請先調整尺寸範圍。
    </el-alert>
    <template v-else>
      <el-radio-group
        v-if="options.length > 1"
        v-model="picked"
        class="neighbours"
      >
        <el-radio
          v-for="(o, i) in options"
          :key="i"
          :value="i"
        >
          {{ o.upper.uid === target.uid ? `和前一段 ${nameOf(o.lower)} 合併` : `和後一段 ${nameOf(o.upper)} 合併` }}
        </el-radio>
      </el-radio-group>

      <p class="dialog-help">
        {{ groupLabel(target) }}：合併後只留下一組公差，請選擇要保留哪一段的代碼和公差。
      </p>
      <table class="compare">
        <thead>
          <tr>
            <th />
            <th
              v-for="row in pair"
              :key="row.uid"
              :class="{ kept: row.uid === keep?.uid }"
            >
              <el-radio
                :model-value="keep?.uid"
                :value="row.uid"
                @change="keepUid = row.uid"
              >
                保留 {{ nameOf(row) }}
              </el-radio>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th>尺寸</th>
            <td
              v-for="row in pair"
              :key="row.uid"
              :class="{ kept: row.uid === keep?.uid }"
            >
              {{ sizesOf(row) }}
            </td>
          </tr>
          <tr
            v-for="line in comparison"
            :key="line.state"
            :class="{ differs: line.differs }"
          >
            <th>{{ line.state }}</th>
            <td :class="{ kept: pair[0].uid === keep?.uid }">
              {{ line.lower }}
            </td>
            <td :class="{ kept: pair[1].uid === keep?.uid }">
              {{ line.upper }}
            </td>
          </tr>
        </tbody>
      </table>
      <p
        v-if="keep && drop"
        class="outcome"
      >
        合併後 <b>{{ nameOf(keep) }}</b> 涵蓋 {{ describeRange(option.range) }}，
        {{ nameOf(drop) }} {{ drop.loaded ? "會被刪除" : "會被移除" }}。按「儲存變更」之前都可以還原。
      </p>
    </template>

    <template #footer>
      <el-button @click="$emit('close')">
        {{ option ? "取消" : "關閉" }}
      </el-button>
      <el-button
        v-if="option"
        type="primary"
        @click="onConfirm"
      >
        合併
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.neighbours {
  margin-bottom: 12px;
}
.compare {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
}
.compare th,
.compare td {
  padding: 6px 12px;
  border: 1px solid var(--el-border-color-lighter);
  text-align: left;
  font-weight: 400;
}
.compare tbody th {
  width: 120px;
  color: #5a6478;
  background: #f7f8fb;
}
.compare .kept {
  background: var(--el-color-success-light-9);
}
.compare .differs td {
  font-weight: 600;
}
.outcome {
  margin: 12px 0 0;
  line-height: 1.6;
}
</style>
