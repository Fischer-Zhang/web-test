<script setup lang="ts">
import { computed, ref } from "vue";

import { apiClient } from "@/api/client";
import ChangeLogTable from "@/components/ChangeLogTable.vue";
import LoadProblem from "@/components/LoadProblem.vue";
import { useAddressFilters } from "@/composables/useAddressFilters";
import { useLoad } from "@/composables/useLoad";
import { useGridsStore } from "@/stores/grids";
import type { ChangeLogPage } from "@/types/api";
import { ACTION_TAGS } from "@/utils/changeActions";
import { type TableGroup, tableGroups } from "@/utils/tablePages";

const PAGE_SIZE = 50;

const tables = useGridsStore();
const data = ref<ChangeLogPage | null>(null);

// `table` may be any table of a group: whoever links here (HistoryLink.vue)
// only knows the one its own page is about.
const { draft, applied, page, follow, apply, toPage } = useAddressFilters([
  "table",
  "key",
  "action",
  "by",
  "from",
  "to",
  "keyword",
]);

const groups = computed<TableGroup[]>(() => {
  const { table } = applied.value;
  const known = tableGroups(tables.grids);
  return table === "" || known.some((g) => g.tables.includes(table))
    ? known
    : [...known, { label: table, tables: [table] }];
});
const group = computed(() => groups.value.find((g) => g.tables.includes(applied.value.table)));
const isFiltered = computed(() => Object.values(applied.value).some((v) => v !== ""));

const { loading, problem, load } = useLoad(
  async () => {
    const { key, action, by, from, to, keyword } = applied.value;
    const params = new URLSearchParams({ page: String(page.value), page_size: String(PAGE_SIZE) });
    for (const table of group.value?.tables ?? []) params.append("table_name", table);
    const others = { record_key: key, action, changed_by: by, date_from: from, date_to: to, keyword };
    for (const [name, value] of Object.entries(others)) if (value) params.set(name, value);
    return (await apiClient.get<ChangeLogPage>("/change-log", { params })).data;
  },
  (answer) => {
    data.value = answer;
  },
);
follow(load);

function onGroup(label: string): void {
  // A record belongs to the kind of data it was picked from.
  apply({ table: groups.value.find((g) => g.label === label)?.tables[0] ?? "", key: "" });
}

function onDate(): void {
  // Typing the year 2026 goes through the years 2, 20 and 202.
  if ([draft.from, draft.to].every((d) => d === "" || d >= "2000")) apply();
}

function clearAll(): void {
  apply({ table: "", key: "", action: "", by: "", from: "", to: "", keyword: "" });
}
</script>

<template>
  <div>
    <div class="page-header">
      <div>
        <h2>修改紀錄</h2>
        <p class="page-hint">
          最新的在最上面，Excel 與網頁的修改都會記在這裡。點「項目」去看那一筆現在的內容。
        </p>
      </div>
    </div>

    <LoadProblem
      :problem="problem"
      @retry="load"
    />

    <div class="surface-card table-card">
      <form
        class="table-tools"
        @submit.prevent="apply()"
      >
        <el-select
          :model-value="group?.label ?? ''"
          placeholder="全部類別"
          clearable
          :value-on-clear="''"
          :empty-values="['']"
          style="width: 150px"
          @change="onGroup"
        >
          <el-option
            v-for="g in groups"
            :key="g.label"
            :label="g.label"
            :value="g.label"
          />
        </el-select>
        <el-select
          v-model="draft.action"
          placeholder="全部動作"
          clearable
          :value-on-clear="''"
          :empty-values="['']"
          style="width: 110px"
          @change="apply()"
        >
          <el-option
            v-for="a in Object.keys(ACTION_TAGS)"
            :key="a"
            :label="a"
            :value="a"
          />
        </el-select>
        <span class="dates">
          <input
            v-model="draft.from"
            type="date"
            class="plain-input"
            aria-label="從哪一天"
            @change="onDate"
          >
          至
          <input
            v-model="draft.to"
            type="date"
            class="plain-input"
            aria-label="到哪一天"
            @change="onDate"
          >
        </span>
        <el-input
          v-model="draft.by"
          placeholder="修改者"
          clearable
          style="width: 130px"
          @clear="apply()"
        />
        <el-input
          v-model="draft.keyword"
          placeholder="搜尋項目、變更內容…"
          clearable
          style="width: 220px"
          @clear="apply()"
        />
        <el-button native-type="submit">
          搜尋
        </el-button>
        <el-button
          v-if="isFiltered"
          text
          class="clear-all"
          @click="clearAll"
        >
          清除條件
        </el-button>
        <span
          v-if="data"
          class="row-count"
        >共 {{ data.total }} 筆</span>
      </form>
      <el-tag
        v-if="applied.key"
        closable
        disable-transitions
        class="only-record"
        @close="apply({ key: '' })"
      >
        只看「{{ applied.key }}」
      </el-tag>

      <ChangeLogTable
        :rows="data?.items ?? []"
        :loading="loading"
        :of-one-record="applied.key !== ''"
        :empty-text="isFiltered ? '沒有符合條件的修改紀錄' : '目前沒有修改紀錄'"
      />

      <el-pagination
        v-if="data && data.total > PAGE_SIZE"
        class="pagination"
        layout="prev, pager, next"
        :current-page="page"
        :page-size="PAGE_SIZE"
        :total="data.total"
        @current-change="toPage"
      />
    </div>
  </div>
</template>

<style scoped>
.dates {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #5a6478;
  font-size: 13px;
}
.dates .plain-input {
  width: 136px;
}
.clear-all {
  margin-left: -8px;
}
.only-record {
  margin-bottom: 12px;
}
.pagination {
  margin-top: 16px;
  justify-content: flex-end;
}
</style>
