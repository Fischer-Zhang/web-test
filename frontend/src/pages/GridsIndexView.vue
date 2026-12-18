<script setup lang="ts">
import { onMounted, ref } from "vue";

import { apiClient } from "@/api/client";
import type { GridListItem } from "@/types/api";

const grids = ref<GridListItem[]>([]);
const loading = ref(true);
const errorMessage = ref("");

async function load(): Promise<void> {
  loading.value = true;
  errorMessage.value = "";
  try {
    const resp = await apiClient.get<GridListItem[]>("/grids");
    grids.value = resp.data;
  } catch {
    errorMessage.value = "讀取清單失敗，請稍後重新整理。";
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
        <h2>通用表格</h2>
        <p class="page-hint">
          黃色格可直接修改的資料表；每一頁的欄位規則都來自資料庫設定，不是寫死在程式裡。
        </p>
      </div>
    </div>

    <el-alert
      v-if="errorMessage"
      :title="errorMessage"
      type="error"
      show-icon
      :closable="false"
    />

    <div class="grid-cards">
      <router-link
        v-for="grid in grids"
        :key="grid.grid_code"
        :to="{ name: 'grid-detail', params: { code: grid.grid_code } }"
        class="grid-card"
      >
        <div class="grid-card-title">{{ grid.title }}</div>
        <div
          v-if="grid.subtitle"
          class="grid-card-subtitle"
        >{{ grid.subtitle }}</div>
      </router-link>
    </div>
  </div>
</template>

<style scoped>
.grid-cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 14px;
}
.grid-card {
  display: block;
  padding: 18px 20px;
  background: #fff;
  border-radius: var(--app-card-radius);
  box-shadow: var(--app-card-shadow);
  border-left: 3px solid transparent;
  text-decoration: none;
  color: inherit;
  transition:
    border-color 0.15s,
    transform 0.15s;
}
.grid-card:hover {
  border-left-color: var(--el-color-primary);
  transform: translateY(-1px);
}
.grid-card-title {
  font-size: 15px;
  font-weight: 600;
  color: #1a2433;
}
.grid-card-subtitle {
  margin-top: 6px;
  font-size: 12px;
  color: #8a94a6;
}
</style>
