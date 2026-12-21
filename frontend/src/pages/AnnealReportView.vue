<script setup lang="ts">
import { onMounted, ref } from "vue";

import { apiClient } from "@/api/client";
import type { AnnealReportResponse } from "@/types/api";

const report = ref<AnnealReportResponse | null>(null);
const loading = ref(true);
const errorMessage = ref("");

async function load(): Promise<void> {
  loading.value = true;
  errorMessage.value = "";
  try {
    const resp = await apiClient.get<AnnealReportResponse>("/anneal-report");
    report.value = resp.data;
  } catch {
    errorMessage.value = "讀取報表失敗，請稍後再試。";
  } finally {
    loading.value = false;
  }
}

function onPrint(): void {
  window.print();
}

function fmt(value: number | null): string {
  return value === null ? "—" : String(value);
}

onMounted(load);
</script>

<template>
  <div v-loading="loading">
    <div class="page-header">
      <div>
        <h2>退火規範報表</h2>
        <p class="page-hint">
          使用中鋼種的標準退火條件，與啟用中的客製退火條件並列；唯讀，可直接列印。
        </p>
      </div>
      <div class="page-actions">
        <el-button
          type="primary"
          @click="onPrint"
        >
          列印
        </el-button>
      </div>
    </div>

    <el-alert
      v-if="errorMessage"
      type="error"
      show-icon
      :title="errorMessage"
      :closable="false"
      class="save-alert"
    />

    <div
      v-if="report"
      class="surface-card section"
    >
      <h3 class="section-title">
        標準退火條件（使用中鋼種）
      </h3>
      <el-table
        :data="report.standard"
        size="small"
        empty-text="沒有使用中鋼種的標準退火條件"
      >
        <el-table-column
          prop="grade_name"
          label="鋼種"
          width="120"
        />
        <el-table-column
          prop="standard"
          label="國籍規格"
          width="140"
        />
        <el-table-column
          prop="category"
          label="類別"
          width="130"
        />
        <el-table-column
          label="保溫溫度(℃)"
          width="100"
        >
          <template #default="{ row }">
            {{ row.hold_temp }}
          </template>
        </el-table-column>
        <el-table-column
          label="保溫時數(h)"
          width="100"
        >
          <template #default="{ row }">
            {{ fmt(row.hold_hours) }}
          </template>
        </el-table-column>
        <el-table-column
          label="升溫速率(℃/h)"
          width="110"
        >
          <template #default="{ row }">
            {{ row.heat_rate }}
          </template>
        </el-table-column>
        <el-table-column
          label="升溫時數(h)"
          width="100"
        >
          <template #default="{ row }">
            {{ fmt(row.heat_hours) }}
          </template>
        </el-table-column>
        <el-table-column
          label="爐冷速率(℃/h)"
          width="110"
        >
          <template #default="{ row }">
            {{ row.cool_rate }}
          </template>
        </el-table-column>
        <el-table-column
          label="爐冷至溫度(℃)"
          width="110"
        >
          <template #default="{ row }">
            {{ row.cool_to_temp }}
          </template>
        </el-table-column>
        <el-table-column
          label="爐冷時數(h)"
          width="100"
        >
          <template #default="{ row }">
            {{ fmt(row.cool_hours) }}
          </template>
        </el-table-column>
        <el-table-column label="HRB範圍（中心）">
          <template #default="{ row }">
            <template v-if="row.hrb_min !== null || row.hrb_max !== null">
              {{ fmt(row.hrb_min) }}–{{ fmt(row.hrb_max) }}（{{ fmt(row.hrb_center) }}）
            </template>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <div
      v-if="report"
      class="surface-card section"
    >
      <h3 class="section-title">
        客製退火條件（啟用中）
      </h3>
      <el-table
        :data="report.custom"
        size="small"
        empty-text="沒有啟用中的客製退火條件"
      >
        <el-table-column
          prop="customer_product"
          label="客戶與產品"
          width="220"
        />
        <el-table-column
          prop="model_category"
          label="型號/類別"
          width="100"
        />
        <el-table-column
          prop="steel_grade"
          label="鋼種"
          width="100"
        />
        <el-table-column
          label="尺寸(mm)"
          width="110"
        >
          <template #default="{ row }">
            {{ row.size_min_mm === null ? row.size_max_mm : `${row.size_min_mm}~${row.size_max_mm}` }}
          </template>
        </el-table-column>
        <el-table-column
          label="第幾次退"
          width="80"
        >
          <template #default="{ row }">
            {{ row.anneal_pass_no }}
          </template>
        </el-table-column>
        <el-table-column
          label="保溫溫度(℃)"
          width="100"
        >
          <template #default="{ row }">
            {{ row.soak_temp }}
          </template>
        </el-table-column>
        <el-table-column
          label="保溫時數(h)"
          width="100"
        >
          <template #default="{ row }">
            {{ row.soak_hours }}
          </template>
        </el-table-column>
        <el-table-column label="硬度範圍（目標）">
          <template #default="{ row }">
            {{ row.hardness_min }}–{{ row.hardness_max }}
            <template v-if="row.hardness_target !== null">
              （{{ row.hardness_target }}）
            </template>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<style scoped>
.save-alert {
  margin-bottom: 16px;
}
.section {
  margin-bottom: 16px;
}
.section-title {
  margin: 0 0 16px;
  font-size: 15px;
  font-weight: 600;
  color: #1a2433;
}
</style>
