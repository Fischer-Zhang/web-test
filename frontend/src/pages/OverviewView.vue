<script setup lang="ts">
import { onMounted, ref } from "vue";

import { apiClient } from "@/api/client";
import type { OverviewPage } from "@/types/api";

const keyword = ref("");
const page = ref(1);
const pageSize = ref(20);
const data = ref<OverviewPage | null>(null);
const loading = ref(false);
const errorMessage = ref("");

async function search(): Promise<void> {
  loading.value = true;
  errorMessage.value = "";
  try {
    const resp = await apiClient.get<OverviewPage>("/overview", {
      params: { keyword: keyword.value, page: page.value, page_size: pageSize.value },
    });
    data.value = resp.data;
  } catch {
    errorMessage.value = "搜尋失敗，請稍後再試。";
  } finally {
    loading.value = false;
  }
}

function onSearchClick(): void {
  page.value = 1;
  void search();
}

function onClear(): void {
  keyword.value = "";
  page.value = 1;
  void search();
}

function onPageChange(newPage: number): void {
  page.value = newPage;
  void search();
}

function formatDateTime(value: string): string {
  return new Date(value).toLocaleString("zh-TW");
}

onMounted(search);
</script>

<template>
  <div>
    <div class="page-header">
      <div>
        <h2>總覽</h2>
        <p class="page-hint">
          唯讀，資料來自 v_param_overview（只涵蓋尺寸公差、材質、退火預設三大類，見 db/business-rules.md）。
        </p>
      </div>
    </div>

    <div class="surface-card">
      <div class="search-bar">
        <el-input
          v-model="keyword"
          placeholder="搜尋項目、對象、範圍、值…"
          clearable
          style="width: 320px"
          @keyup.enter="onSearchClick"
          @clear="onClear"
        />
        <el-button
          type="primary"
          @click="onSearchClick"
        >
          搜尋
        </el-button>
        <span
          v-if="data"
          class="result-count"
        >共 {{ data.total }} 筆</span>
      </div>

      <el-alert
        v-if="errorMessage"
        :title="errorMessage"
        type="error"
        show-icon
        :closable="false"
      />

      <el-table
        v-loading="loading"
        :data="data?.items ?? []"
        size="small"
        empty-text="沒有符合的資料"
        style="margin-top: 12px"
      >
        <el-table-column
          prop="category"
          label="分類"
          width="90"
        />
        <el-table-column
          prop="subcategory"
          label="子分類"
          width="110"
        />
        <el-table-column
          prop="target"
          label="對象"
          width="160"
        />
        <el-table-column
          prop="item"
          label="項目"
          width="160"
        />
        <el-table-column
          prop="range_text"
          label="範圍"
          width="140"
        />
        <el-table-column
          prop="value_text"
          label="值"
        />
        <el-table-column
          prop="unit"
          label="單位"
          width="70"
        />
        <el-table-column
          prop="updated_by"
          label="最後修改者"
          width="120"
        />
        <el-table-column
          label="最後修改時間"
          width="160"
        >
          <template #default="{ row }">
            {{ formatDateTime(row.updated_at) }}
          </template>
        </el-table-column>
      </el-table>

      <el-pagination
        v-if="data && data.total > 0"
        class="pagination"
        layout="prev, pager, next, total"
        :current-page="page"
        :page-size="pageSize"
        :total="data.total"
        @current-change="onPageChange"
      />
    </div>
  </div>
</template>

<style scoped>
.search-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
}
.result-count {
  color: #606266;
  font-size: 13px;
}
.pagination {
  margin-top: 16px;
  justify-content: flex-end;
}
</style>
