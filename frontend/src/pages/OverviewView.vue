<script setup lang="ts">
import { computed, ref } from "vue";
import { useRouter } from "vue-router";

import { apiClient } from "@/api/client";
import LoadProblem from "@/components/LoadProblem.vue";
import { useAddressFilters } from "@/composables/useAddressFilters";
import { useLoad } from "@/composables/useLoad";
import { useGridsStore } from "@/stores/grids";
import type { OverviewPage, OverviewRow } from "@/types/api";
import { formatDateTime } from "@/utils/format";
import { overviewLink, recordOf } from "@/utils/tablePages";

const PAGE_SIZE = 50;
// What the database view v_param_overview covers.
const CATEGORIES = ["尺寸公差", "材質", "退火預設"];

const router = useRouter();
const tables = useGridsStore();
const data = ref<OverviewPage | null>(null);

const { draft, applied, page, follow, apply, toPage } = useAddressFilters(["keyword", "category", "inactive"]);
const withInactive = computed({
  get: () => draft.inactive !== "",
  set: (on: boolean) => apply({ inactive: on ? "1" : "" }),
});

const { loading, problem, load } = useLoad(
  async () => {
    const { keyword, category, inactive } = applied.value;
    const params = {
      keyword,
      category,
      include_inactive: inactive !== "",
      page: page.value,
      page_size: PAGE_SIZE,
    };
    return (await apiClient.get<OverviewPage>("/overview", { params })).data;
  },
  (answer) => {
    data.value = answer;
  },
);
follow(load);

const asRow = (row: unknown): OverviewRow => row as OverviewRow;
const linkOf = (row: unknown): string | null => overviewLink(asRow(row), tables.grids);
const isActive = (row: OverviewRow): boolean => row.status !== "停用";

/** The other two kinds have no code: they are what 對象 and 項目 say. */
function codeOf(row: OverviewRow): string {
  return row.source_table === "tolerance_values" ? recordOf(row.source_table, row.item_key ?? "") : "";
}
const hasCodes = computed(() => data.value?.items.some((row) => codeOf(row) !== "") ?? false);

function open(row: unknown): void {
  const to = linkOf(row);
  // Marking some text to copy it is not a click on the row.
  if (to && !window.getSelection()?.toString()) void router.push(to);
}
</script>

<template>
  <div>
    <div class="page-header">
      <div>
        <h2>總覽</h2>
        <p class="page-hint">
          一次搜尋尺寸公差、鋼種材質、客製退火三大類；點一列就到那筆資料的頁面。其他資料請從上方選單進去看。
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
        <el-input
          v-model="draft.keyword"
          placeholder="搜尋代碼、對象、項目、範圍、值…"
          clearable
          style="width: 300px"
          @clear="apply()"
        />
        <el-button
          type="primary"
          native-type="submit"
        >
          搜尋
        </el-button>
        <el-select
          v-model="draft.category"
          placeholder="全部分類"
          clearable
          :value-on-clear="''"
          :empty-values="['']"
          style="width: 130px"
          @change="apply()"
        >
          <el-option
            v-for="c in CATEGORIES"
            :key="c"
            :label="c"
            :value="c"
          />
        </el-select>
        <el-checkbox v-model="withInactive">
          包含停用
        </el-checkbox>
        <span
          v-if="data"
          class="row-count"
        >共 {{ data.total }} 筆</span>
      </form>

      <el-table
        v-loading="loading"
        :data="data?.items ?? []"
        size="small"
        empty-text="沒有符合條件的資料"
        :row-class-name="({ row }: { row: unknown }) => (isActive(asRow(row)) ? '' : 'row-inactive')"
        class="overview-table"
        @row-click="open"
      >
        <el-table-column
          prop="category"
          label="分類"
          width="84"
        />
        <el-table-column
          prop="subcategory"
          label="子分類"
          width="110"
        />
        <el-table-column
          v-if="hasCodes"
          label="代碼"
          width="100"
        >
          <template #default="{ row }">
            {{ codeOf(asRow(row)) }}
          </template>
        </el-table-column>
        <el-table-column
          label="對象"
          min-width="190"
        >
          <template #default="{ row }">
            <router-link
              v-if="linkOf(row)"
              class="link-more"
              :to="linkOf(row)!"
              @click.stop
            >
              {{ asRow(row).target || "—" }}
            </router-link>
            <span v-else>{{ asRow(row).target }}</span>
          </template>
        </el-table-column>
        <el-table-column
          prop="item"
          label="項目"
          min-width="120"
        />
        <el-table-column
          prop="range_text"
          label="範圍"
          min-width="130"
        />
        <el-table-column
          label="值"
          min-width="220"
        >
          <template #default="{ row }">
            {{ asRow(row).value_text ?? "—" }}
          </template>
        </el-table-column>
        <el-table-column
          prop="unit"
          label="單位"
          width="60"
        />
        <el-table-column
          label="狀態"
          width="76"
        >
          <template #default="{ row }">
            <el-tag
              size="small"
              disable-transitions
              :type="isActive(asRow(row)) ? 'success' : 'info'"
            >
              {{ asRow(row).status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column
          prop="updated_by"
          label="最後修改者"
          width="100"
          show-overflow-tooltip
        />
        <el-table-column
          label="最後修改時間"
          width="150"
        >
          <template #default="{ row }">
            <span class="nowrap">{{ formatDateTime(asRow(row).updated_at) }}</span>
          </template>
        </el-table-column>
      </el-table>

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
.overview-table :deep(.el-table__row) {
  cursor: pointer;
}
.pagination {
  margin-top: 16px;
  justify-content: flex-end;
}
</style>
