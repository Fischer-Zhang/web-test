<script setup lang="ts">
import { onMounted, ref } from "vue";

import { apiClient } from "@/api/client";
import LoadProblem from "@/components/LoadProblem.vue";
import { useLoad } from "@/composables/useLoad";
import type { FurnaceGroupResponse } from "@/types/api";

const hourTolerance = ref<number | null>(0);
const tempTolerance = ref<number | null>(20);
const maxGroups = ref<number | null>(null);

const result = ref<FurnaceGroupResponse | null>(null);

const { loading, problem, load } = useLoad(
  async () => {
    const params = {
      hour_tolerance: hourTolerance.value ?? 0,
      temp_tolerance: tempTolerance.value ?? 0,
      max_groups: maxGroups.value ?? undefined,
    };
    return (await apiClient.get<FurnaceGroupResponse>("/furnace-groups", { params })).data;
  },
  (data) => {
    result.value = data;
  },
);
onMounted(load);

function formatRange(min: number, max: number, unit: string): string {
  return min === max ? `${min}${unit}` : `${min}–${max}${unit}`;
}
</script>

<template>
  <div v-loading="loading">
    <div class="page-header">
      <div>
        <h2>併爐分組</h2>
        <p class="page-hint">
          依時數、溫度相近程度，把使用中鋼種的標準退火條件和啟用中的客製退火條件分成可以併爐的組別。
        </p>
      </div>
    </div>

    <div class="surface-card filter-card">
      <div class="filter-bar">
        <div class="filter-item">
          <span class="filter-label">時數容許範圍 (h)</span>
          <el-input-number
            v-model="hourTolerance"
            :min="0"
            :controls="false"
            style="width: 110px"
          />
        </div>
        <div class="filter-item">
          <span class="filter-label">溫度容許範圍 (℃)</span>
          <el-input-number
            v-model="tempTolerance"
            :min="0"
            :controls="false"
            style="width: 110px"
          />
        </div>
        <div class="filter-item">
          <span class="filter-label">分組數上限（選填）</span>
          <el-input-number
            v-model="maxGroups"
            :min="1"
            :controls="false"
            clearable
            style="width: 110px"
          />
        </div>
        <el-button
          type="primary"
          @click="load"
        >
          重新計算
        </el-button>
      </div>
    </div>

    <!-- More groups than allowed is an answer, not a failure to get one. -->
    <el-alert
      v-if="problem?.kind === 'invalid'"
      type="warning"
      show-icon
      :title="problem.title"
      class="notice"
      :closable="false"
    />
    <LoadProblem
      v-else
      :problem="problem"
      @retry="load"
    />

    <div
      v-if="result && !problem"
      class="group-grid"
    >
      <div
        v-for="(group, idx) in result.groups"
        :key="idx"
        class="surface-card group-card"
      >
        <div class="group-title">
          {{ formatRange(group.temp_min, group.temp_max, "℃") }} ×
          {{ formatRange(group.hours_min, group.hours_max, "h") }}
          <span class="group-count">（{{ group.count }} 筆）</span>
        </div>
        <el-table
          :data="group.items"
          size="small"
        >
          <el-table-column
            prop="source"
            label="來源"
            width="70"
          />
          <el-table-column
            prop="label"
            label="項目"
          />
          <el-table-column
            label="溫度(℃)"
            width="90"
          >
            <template #default="{ row }">
              {{ row.temp }}
            </template>
          </el-table-column>
          <el-table-column
            label="時數(h)"
            width="90"
          >
            <template #default="{ row }">
              {{ row.hours }}
            </template>
          </el-table-column>
        </el-table>
      </div>
      <p
        v-if="result.groups.length === 0"
        class="page-hint"
      >
        目前沒有可分組的資料（沒有使用中鋼種的標準退火條件，也沒有啟用中的客製退火條件）。
      </p>
    </div>
  </div>
</template>

<style scoped>
.filter-card {
  margin-bottom: 16px;
}
.filter-bar {
  display: flex;
  align-items: flex-end;
  gap: 20px;
}
.filter-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.filter-label {
  font-size: 12.5px;
  color: #8a94a6;
}
.group-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
  gap: 16px;
  /* Cards are as tall as their own rows; stretching a short one to match the
     tallest in its row only leaves a big empty box. */
  align-items: start;
}
.group-card {
  padding: 16px;
}
.group-title {
  font-size: 15px;
  font-weight: 600;
  color: #1a2433;
  margin-bottom: 10px;
}
.group-count {
  font-weight: 400;
  color: #8a94a6;
  font-size: 13px;
}
</style>
