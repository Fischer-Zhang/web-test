<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";

import { apiClient } from "@/api/client";
import type { SteelGradeListItem } from "@/types/api";
import { formatDateTime } from "@/utils/format";

const router = useRouter();
const keyword = ref("");
const statusFilter = ref("");
const items = ref<SteelGradeListItem[]>([]);
const loading = ref(false);

async function load(): Promise<void> {
  loading.value = true;
  try {
    const resp = await apiClient.get<SteelGradeListItem[]>("/steel-grades", {
      params: { keyword: keyword.value || undefined, status_filter: statusFilter.value || undefined },
    });
    items.value = resp.data;
  } finally {
    loading.value = false;
  }
}

function onSearch(): void {
  void load();
}

function goToEdit(row: SteelGradeListItem): void {
  void router.push({ name: "steel-grade-edit", params: { id: row.id } });
}

function goToNew(): void {
  void router.push({ name: "steel-grade-new" });
}

onMounted(load);
</script>

<template>
  <div>
    <div class="page-header">
      <div>
        <h2>鋼種清單</h2>
        <p class="page-hint">
          點一列即可編輯；化學成分與退火條件的細節在編輯頁內。
        </p>
      </div>
      <div class="page-actions">
        <el-button
          type="primary"
          @click="goToNew"
        >
          新增鋼種
        </el-button>
      </div>
    </div>

    <div class="surface-card">
      <div class="filter-bar">
        <el-input
          v-model="keyword"
          placeholder="搜尋名稱、國籍規格、類別…"
          clearable
          style="width: 280px"
          @keyup.enter="onSearch"
          @clear="onSearch"
        />
        <el-select
          v-model="statusFilter"
          placeholder="使用狀態"
          clearable
          style="width: 140px"
          @change="onSearch"
        >
          <el-option
            label="使用中"
            value="使用中"
          />
          <el-option
            label="停用"
            value="停用"
          />
        </el-select>
        <el-button @click="onSearch">
          搜尋
        </el-button>
      </div>

      <el-table
        v-loading="loading"
        :data="items"
        size="small"
        empty-text="沒有符合的鋼種"
        @row-click="goToEdit"
      >
        <el-table-column
          prop="name"
          label="鋼種名稱"
          width="160"
        />
        <el-table-column
          prop="short_name"
          label="簡稱"
          width="100"
        />
        <el-table-column
          prop="standard"
          label="國籍規格"
          width="160"
        />
        <el-table-column
          prop="category"
          label="類別"
          width="140"
        />
        <el-table-column
          prop="subcategory"
          label="子類別"
          width="120"
        />
        <el-table-column
          label="使用狀態"
          width="90"
        >
          <template #default="{ row }">
            <el-tag :type="row.status === '使用中' ? 'success' : 'info'">
              {{ row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column
          prop="updated_by"
          label="最後修改者"
          width="120"
        />
        <el-table-column
          label="最後修改時間"
          min-width="170"
        >
          <template #default="{ row }">
            <span class="nowrap">{{ formatDateTime(row.updated_at) }}</span>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<style scoped>
.filter-bar {
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
}
:deep(.el-table__row) {
  cursor: pointer;
}
</style>
