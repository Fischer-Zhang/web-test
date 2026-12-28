<script setup lang="ts">
import { computed, onMounted, ref } from "vue";

import LoadProblem from "@/components/LoadProblem.vue";
import { useLoad } from "@/composables/useLoad";
import { isoDate } from "@/utils/format";

import { api } from "../api";
import ChangeLogTable from "../components/ChangeLogTable.vue";
import type { CatalogItem, ChangeLogPage, ChangeLogRow, DashboardStats } from "../types";
import { CATALOG_STATUS, COUNTED, summarize } from "../utils/propCatalog";
import { CONSOLE } from "../utils/tablePages";

const stats = ref<DashboardStats | null>(null);
const recentChanges = ref<ChangeLogRow[]>([]);
const items = ref<CatalogItem[]>([]);

const { loading, problem, load } = useLoad(
  async () => {
    const [numbers, log, catalog] = await Promise.all([
      api.get<DashboardStats>("/dashboard"),
      api.get<ChangeLogPage>("/change-log", { params: { page_size: 10 } }),
      api.get<CatalogItem[]>("/prop-catalog"),
    ]);
    return { numbers: numbers.data, log: log.data, catalog: catalog.data };
  },
  (data) => {
    stats.value = data.numbers;
    recentChanges.value = data.log.items;
    items.value = data.catalog;
  },
);
onMounted(load);

const tiles = computed(() => {
  const s = stats.value;
  if (!s) return [];
  const today = isoDate();
  return [
    { label: "鋼種總數", value: s.total_grades, to: `${CONSOLE}/steel-grades` },
    { label: "使用中鋼種", value: s.active_grades, to: `${CONSOLE}/steel-grades?status=使用中`, accent: "success" },
    { label: "公差尺寸段", value: s.tolerance_segments, to: `${CONSOLE}/tolerances` },
    {
      label: "啟用退火條件",
      value: s.active_anneal_conditions,
      to: `${CONSOLE}/anneal-report`,
      accent: "success",
    },
    {
      label: "今日修改筆數",
      value: s.changes_today,
      to: `${CONSOLE}/change-log?from=${today}&to=${today}`,
      accent: "warning",
    },
  ];
});

const catalog = computed(() => summarize(items.value));
/** What is still to be done, state by state. */
const unfinished = computed(() => COUNTED.filter((s) => s !== "built" && catalog.value.counts[s] > 0));
</script>

<template>
  <div v-loading="loading">
    <div class="page-header">
      <div>
        <h2>主控台</h2>
        <p class="page-hint">
          製程參數系統現況一覽，與 Excel 共用同一份資料庫。點數字可以看明細。
        </p>
      </div>
    </div>

    <LoadProblem
      :problem="problem"
      @retry="load"
    />

    <template v-if="stats && !problem">
      <div class="stat-row">
        <router-link
          v-for="tile in tiles"
          :key="tile.label"
          :to="tile.to"
          class="stat-tile"
          :class="tile.accent && `accent-${tile.accent}`"
        >
          <span class="stat-value">{{ tile.value }}</span>
          <span class="stat-label">{{ tile.label }}</span>
        </router-link>
      </div>

      <div
        v-if="catalog.managed"
        class="surface-card section"
      >
        <div class="section-header">
          <span class="section-title">列管預設值</span>
          <router-link
            :to="{ name: 'param-console.prop-catalog' }"
            class="link-more"
          >
            查看管理項目
          </router-link>
        </div>
        <div class="catalog">
          <div
            class="catalog-bar"
            role="img"
            :aria-label="`完成 ${catalog.percent}%`"
          >
            <div :style="{ width: `${catalog.percent}%` }" />
          </div>
          <span class="catalog-text">
            {{ catalog.managed }} 項中已建置 <b>{{ catalog.counts.built }}</b> 項（{{ catalog.percent }}%）
          </span>
          <router-link
            v-for="s in unfinished"
            :key="s"
            :to="{ name: 'param-console.prop-catalog', query: { status: s } }"
            class="catalog-todo"
            :title="CATALOG_STATUS[s].help"
          >
            <el-tag
              :type="CATALOG_STATUS[s].tag"
              disable-transitions
            >
              {{ CATALOG_STATUS[s].label }} {{ catalog.counts[s] }}
            </el-tag>
          </router-link>
        </div>
      </div>

      <div class="surface-card section">
        <div class="section-header">
          <span class="section-title">最近修改</span>
          <router-link
            :to="{ name: 'param-console.change-log' }"
            class="link-more"
          >
            查看全部
          </router-link>
        </div>
        <ChangeLogTable
          :rows="recentChanges"
          empty-text="目前沒有修改紀錄"
        />
      </div>
    </template>
  </div>
</template>

<style scoped>
.stat-row {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 16px;
  margin-bottom: 16px;
}
/* Explicit steps so a narrow window never leaves one stretched card alone on
   the second row (auto-fit gave 4 + 1 at some widths). */
@media (max-width: 1000px) {
  .stat-row {
    grid-template-columns: repeat(3, 1fr);
  }
}
@media (max-width: 640px) {
  .stat-row {
    grid-template-columns: repeat(2, 1fr);
  }
}
.stat-tile {
  display: flex;
  flex-direction: column;
  gap: 6px;
  background: #fff;
  border-radius: var(--app-card-radius);
  box-shadow: var(--app-card-shadow);
  padding: 18px 20px;
  border-left: 3px solid var(--el-color-primary-light-5);
  text-decoration: none;
}
.stat-tile:hover {
  background: #fafbfe;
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
  font-size: 13px;
  color: #5a6478;
}
.section {
  margin-bottom: 16px;
}
.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 14px;
}
.section-title {
  font-size: 15px;
  font-weight: 600;
  color: #1a2433;
}
.catalog {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 16px;
}
.catalog-bar {
  flex: 1 1 240px;
  height: 10px;
  border-radius: 5px;
  background: #e8ecf3;
  overflow: hidden;
}
.catalog-bar > div {
  height: 100%;
  background: var(--el-color-success);
}
.catalog-text {
  color: #33415c;
  font-size: 14px;
}
.catalog-todo .el-tag {
  cursor: pointer;
}
</style>
