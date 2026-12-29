<script setup lang="ts">
import { computed, ref } from "vue";
import { useRouter } from "vue-router";

import LoadProblem from "@/components/LoadProblem.vue";
import { useLoad } from "@/composables/useLoad";
import { useAuthStore } from "@/stores/auth";
import { formatDateTime } from "@/utils/format";

import { api } from "../api";
import { useAddressFilters } from "../composables/useAddressFilters";
import type { SteelGradeListItem } from "../types";
import { HARDNESS_KINDS, hardnessText } from "../utils/hardness";

const router = useRouter();
const auth = useAuthStore();
const items = ref<SteelGradeListItem[] | null>(null);

const { draft, applied, follow, apply } = useAddressFilters(["keyword", "status"]);
const isFiltered = computed(() => applied.value.keyword !== "" || applied.value.status !== "");

const { loading, problem, load } = useLoad(
  async () => {
    const { keyword, status } = applied.value;
    const params = { keyword: keyword || undefined, status_filter: status || undefined };
    return (await api.get<SteelGradeListItem[]>("/steel-grades", { params })).data;
  },
  (data) => {
    items.value = data;
  },
);
follow(load);

const asRow = (row: unknown): SteelGradeListItem => row as SteelGradeListItem;
const pageOf = (row: unknown) => ({ name: "param-console.steel-grade-edit", params: { id: asRow(row).id } });

function open(row: unknown): void {
  // Marking some text to copy it is not a click on the row.
  if (!window.getSelection()?.toString()) void router.push(pageOf(row));
}
</script>

<template>
  <div>
    <div class="page-header">
      <div>
        <h2>鋼種清單</h2>
        <p class="page-hint">
          點一列就到該鋼種的頁面，{{ auth.canEdit ? "在那裡修改" : "可以看到" }}化學成分與標準退火條件。
        </p>
      </div>
      <div
        v-if="auth.canEdit"
        class="page-actions"
      >
        <el-button
          type="primary"
          @click="router.push({ name: 'param-console.steel-grade-new' })"
        >
          新增鋼種
        </el-button>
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
          placeholder="搜尋名稱、簡稱、代碼、規格、類別…"
          clearable
          style="width: 300px"
          @clear="apply()"
        />
        <el-button native-type="submit">
          搜尋
        </el-button>
        <el-select
          v-model="draft.status"
          placeholder="全部狀態"
          clearable
          :value-on-clear="''"
          :empty-values="['']"
          style="width: 120px"
          @change="apply()"
        >
          <el-option
            v-for="s in ['使用中', '停用']"
            :key="s"
            :label="s"
            :value="s"
          />
        </el-select>
        <span
          v-if="items"
          class="row-count"
        >{{ isFiltered ? "找到" : "共" }} {{ items.length }} 個鋼種</span>
      </form>

      <el-table
        v-loading="loading"
        :data="items ?? []"
        size="small"
        :empty-text="isFiltered ? '沒有符合條件的鋼種' : '還沒有任何鋼種'"
        :row-class-name="({ row }: { row: unknown }) => (asRow(row).status === '停用' ? 'row-inactive' : '')"
        max-height="calc(100vh - 260px)"
        class="grades"
        @row-click="open"
      >
        <el-table-column
          label="鋼種名稱"
          min-width="125"
        >
          <template #default="{ row }">
            <router-link
              class="link-more"
              :to="pageOf(row)"
              @click.stop
            >
              {{ asRow(row).name }}
            </router-link>
          </template>
        </el-table-column>
        <el-table-column
          prop="short_name"
          label="簡稱"
          width="70"
        />
        <el-table-column
          prop="code"
          label="代碼"
          width="60"
        />
        <el-table-column
          prop="standard"
          label="國籍規格"
          min-width="140"
        />
        <el-table-column
          prop="category"
          label="類別"
          min-width="130"
        />
        <el-table-column
          prop="subcategory"
          label="子類別"
          min-width="110"
        />
        <el-table-column
          v-for="(label, kind) in HARDNESS_KINDS"
          :key="kind"
          :label="`${label}硬度`"
          width="105"
        >
          <template #default="{ row }">
            <span class="nowrap">{{ hardnessText(asRow(row).annealing, kind) || "—" }}</span>
          </template>
        </el-table-column>
        <el-table-column
          label="使用狀態"
          width="80"
        >
          <template #default="{ row }">
            <el-tag
              size="small"
              disable-transitions
              :type="asRow(row).status === '使用中' ? 'success' : 'info'"
            >
              {{ asRow(row).status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column
          prop="updated_by"
          label="最後修改者"
          width="95"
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
    </div>
  </div>
</template>

<style scoped>
.grades :deep(.el-table__row) {
  cursor: pointer;
}
</style>
