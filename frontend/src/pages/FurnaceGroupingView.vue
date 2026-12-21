<script setup lang="ts">
import type { AxiosError } from "axios";
import { onMounted, ref } from "vue";

import { apiClient } from "@/api/client";
import type { FurnaceGroupResponse } from "@/types/api";

const hourTolerance = ref(0);
const tempTolerance = ref(20);
const maxGroups = ref<number | null>(null);

const result = ref<FurnaceGroupResponse | null>(null);
const loading = ref(false);
const errorMessage = ref("");

function formatRange(min: number, max: number, unit: string): string {
  return min === max ? `${min}${unit}` : `${min}–${max}${unit}`;
}

async function load(): Promise<void> {
  loading.value = true;
  errorMessage.value = "";
  try {
    const resp = await apiClient.get<FurnaceGroupResponse>("/furnace-groups", {
      params: {
        hour_tolerance: hourTolerance.value,
        temp_tolerance: tempTolerance.value,
        max_groups: maxGroups.value ?? undefined,
      },
    });
    result.value = resp.data;
  } catch (err) {
    const axiosErr = err as AxiosError<{ detail?: unknown }>;
    result.value = null;
    // detail is a plain string for the business-rule error this page's own
    // bounds (min=0) are meant to avoid (see TooManyGroupsError); if the
    // request ever reaches FastAPI's own query validation instead (e.g. a
    // value outside the ge= constraints), detail comes back as a list of
    // structured objects, not a string -- fall back rather than render that.
    const detail = axiosErr.response?.data?.detail;
    errorMessage.value = typeof detail === "string" ? detail : "計算失敗，請稍後再試。";
  } finally {
    loading.value = false;
  }
}

onMounted(load);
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

    <el-alert
      v-if="errorMessage"
      type="error"
      show-icon
      :title="errorMessage"
      class="save-alert"
      :closable="false"
    />

    <div
      v-if="result"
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
.save-alert {
  margin-bottom: 16px;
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
