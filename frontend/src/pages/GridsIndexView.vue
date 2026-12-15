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
    <h2>通用表格</h2>
    <p class="hint">
      黃色格可直接修改的資料表；每一頁的欄位規則都來自資料庫設定，不是寫死在程式裡。
    </p>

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
        :to="`/grids/${grid.grid_code}`"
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
.hint {
  color: #909399;
  font-size: 13px;
  margin: 4px 0 16px;
}
.grid-cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 12px;
  max-width: 900px;
}
.grid-card {
  display: block;
  padding: 16px;
  background: #fff;
  border: 1px solid #e4e7ed;
  border-radius: 6px;
  text-decoration: none;
  color: inherit;
  transition: border-color 0.15s;
}
.grid-card:hover {
  border-color: #409eff;
}
.grid-card-title {
  font-size: 15px;
  font-weight: 500;
}
.grid-card-subtitle {
  margin-top: 4px;
  font-size: 12px;
  color: #909399;
}
</style>
