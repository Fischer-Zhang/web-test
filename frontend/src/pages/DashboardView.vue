<script setup lang="ts">
import { onMounted, ref } from "vue";

import { apiClient } from "@/api/client";
import type { ChangeLogRow, DashboardStats } from "@/types/api";

const stats = ref<DashboardStats | null>(null);
const recentChanges = ref<ChangeLogRow[]>([]);
const loading = ref(true);
const errorMessage = ref("");

async function load(): Promise<void> {
  loading.value = true;
  errorMessage.value = "";
  try {
    const [statsResp, logResp] = await Promise.all([
      apiClient.get<DashboardStats>("/dashboard"),
      apiClient.get<{ items: ChangeLogRow[] }>("/change-log", { params: { page_size: 10 } }),
    ]);
    stats.value = statsResp.data;
    recentChanges.value = logResp.data.items;
  } catch {
    errorMessage.value = "讀取主控台資料失敗，請稍後重新整理。";
  } finally {
    loading.value = false;
  }
}

function formatDateTime(value: string): string {
  return new Date(value).toLocaleString("zh-TW");
}

onMounted(load);
</script>

<template>
  <div v-loading="loading">
    <div class="page-header">
      <div>
        <h2>主控台</h2>
        <p class="page-hint">
          製程參數系統現況一覽，與 Excel 共用同一份資料庫。
        </p>
      </div>
    </div>

    <el-alert
      v-if="errorMessage"
      :title="errorMessage"
      type="error"
      show-icon
      :closable="false"
      class="dash-error"
    />

    <div
      v-if="stats"
      class="stat-row"
    >
      <div class="stat-tile">
        <div class="stat-value">
          {{ stats.total_grades }}
        </div>
        <div class="stat-label">
          鋼種總數
        </div>
      </div>
      <div class="stat-tile accent-success">
        <div class="stat-value">
          {{ stats.active_grades }}
        </div>
        <div class="stat-label">
          使用中鋼種
        </div>
      </div>
      <div class="stat-tile">
        <div class="stat-value">
          {{ stats.tolerance_segments }}
        </div>
        <div class="stat-label">
          公差尺寸段
        </div>
      </div>
      <div class="stat-tile accent-warning">
        <div class="stat-value">
          {{ stats.changes_today }}
        </div>
        <div class="stat-label">
          今日修改筆數
        </div>
      </div>
      <div class="stat-tile accent-success">
        <div class="stat-value">
          {{ stats.active_anneal_conditions }}
        </div>
        <div class="stat-label">
          啟用退火條件
        </div>
      </div>
    </div>

    <div class="surface-card recent-card">
      <div class="recent-header">
        <span class="recent-title">最近修改</span>
        <router-link :to="{ name: 'change-log' }">
          查看全部
        </router-link>
      </div>
      <el-table
        :data="recentChanges"
        size="small"
        empty-text="目前沒有修改紀錄"
      >
        <el-table-column
          label="時間"
          width="160"
        >
          <template #default="{ row }">
            {{ formatDateTime(row.changed_at) }}
          </template>
        </el-table-column>
        <el-table-column
          prop="changed_by"
          label="修改者"
          width="120"
        />
        <el-table-column
          prop="action_type"
          label="動作"
          width="80"
        />
        <el-table-column
          prop="table_name"
          label="對象"
          width="160"
        />
        <el-table-column
          prop="record_key"
          label="項目"
          width="180"
        />
        <el-table-column
          prop="change_note"
          label="變更內容"
        />
      </el-table>
    </div>
  </div>
</template>

<style scoped>
.dash-error {
  margin-bottom: 16px;
}
.stat-row {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 16px;
  margin-bottom: 24px;
}
.stat-tile {
  background: #fff;
  border-radius: var(--app-card-radius);
  box-shadow: var(--app-card-shadow);
  padding: 18px 20px;
  border-left: 3px solid var(--el-color-primary-light-5);
}
.stat-tile.accent-success {
  border-left-color: var(--el-color-success);
}
.stat-tile.accent-warning {
  border-left-color: var(--el-color-warning);
}
.stat-value {
  font-size: 28px;
  font-weight: 700;
  color: #1a2433;
  line-height: 1.2;
}
.stat-label {
  margin-top: 6px;
  font-size: 13px;
  color: #8a94a6;
}
.recent-card {
  max-width: 1000px;
}
.recent-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 14px;
}
.recent-title {
  font-size: 15px;
  font-weight: 600;
  color: #1a2433;
}
</style>
