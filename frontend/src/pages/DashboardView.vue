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
    <el-alert
      v-if="errorMessage"
      :title="errorMessage"
      type="error"
      show-icon
      :closable="false"
      class="dash-error"
    />

    <el-row
      v-if="stats"
      :gutter="16"
      class="stat-row"
    >
      <el-col :span="4">
        <el-card shadow="never">
          <el-statistic
            title="鋼種總數"
            :value="stats.total_grades"
          />
        </el-card>
      </el-col>
      <el-col :span="4">
        <el-card shadow="never">
          <el-statistic
            title="使用中鋼種"
            :value="stats.active_grades"
          />
        </el-card>
      </el-col>
      <el-col :span="4">
        <el-card shadow="never">
          <el-statistic
            title="公差尺寸段"
            :value="stats.tolerance_segments"
          />
        </el-card>
      </el-col>
      <el-col :span="4">
        <el-card shadow="never">
          <el-statistic
            title="今日修改筆數"
            :value="stats.changes_today"
          />
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="never">
          <el-statistic
            title="啟用退火條件"
            :value="stats.active_anneal_conditions"
          />
        </el-card>
      </el-col>
    </el-row>

    <el-card class="recent-card">
      <template #header>
        <div class="recent-header">
          <span>最近修改</span>
          <router-link to="/change-log">查看全部</router-link>
        </div>
      </template>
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
    </el-card>
  </div>
</template>

<style scoped>
.dash-error {
  margin-bottom: 16px;
}
.stat-row {
  margin-bottom: 24px;
}
.recent-card {
  max-width: 1000px;
}
.recent-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
</style>
