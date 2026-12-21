<script setup lang="ts">
import { onMounted, ref } from "vue";

import { apiClient } from "@/api/client";
import type { ChangeLogPage } from "@/types/api";
import { formatDateTime } from "@/utils/format";

const tableFilter = ref("");
const page = ref(1);
const pageSize = ref(20);
const data = ref<ChangeLogPage | null>(null);
const loading = ref(false);

async function load(): Promise<void> {
  loading.value = true;
  try {
    const resp = await apiClient.get<ChangeLogPage>("/change-log", {
      params: { table_name: tableFilter.value || undefined, page: page.value, page_size: pageSize.value },
    });
    data.value = resp.data;
  } finally {
    loading.value = false;
  }
}

function onFilterChange(): void {
  page.value = 1;
  void load();
}

function onPageChange(newPage: number): void {
  page.value = newPage;
  void load();
}

onMounted(load);
</script>

<template>
  <div>
    <div class="page-header">
      <div>
        <h2>修改紀錄</h2>
        <p class="page-hint">
          最新的在最上面，Excel 與網頁的修改都會顯示在這裡。
        </p>
      </div>
    </div>

    <div class="surface-card">
      <div class="filter-bar">
        <el-input
          v-model="tableFilter"
          placeholder="依資料表名稱篩選，例如 steel_grades"
          clearable
          style="width: 340px"
          @keyup.enter="onFilterChange"
          @clear="onFilterChange"
        />
        <el-button @click="onFilterChange">
          篩選
        </el-button>
      </div>

      <el-table
        v-loading="loading"
        :data="data?.items ?? []"
        size="small"
        empty-text="目前沒有修改紀錄"
      >
        <el-table-column
          label="時間"
          width="170"
        >
          <template #default="{ row }">
            <span class="nowrap">{{ formatDateTime(row.changed_at) }}</span>
          </template>
        </el-table-column>
        <el-table-column
          prop="changed_by"
          label="修改者"
          width="170"
        />
        <el-table-column
          prop="action_type"
          label="動作"
          width="80"
        />
        <el-table-column
          prop="table_name"
          label="對象(資料表)"
          width="180"
        />
        <el-table-column
          prop="record_key"
          label="項目"
          width="200"
        />
        <el-table-column
          prop="change_note"
          label="變更內容"
          min-width="260"
        />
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
.filter-bar {
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
}
.pagination {
  margin-top: 16px;
  justify-content: flex-end;
}
</style>
