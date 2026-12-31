<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import LoadProblem from "@/components/LoadProblem.vue";
import PageHeader from "@/components/PageHeader.vue";
import { useLoad } from "@/composables/useLoad";
import { useAuthStore } from "@/stores/auth";

import { api } from "../api";
import TreeCell from "../components/TreeCell.vue";
import { useGridsStore } from "../stores/grids";
import type { CatalogItem, CatalogStatus } from "../types";
import { CATALOG_STATUS, COUNTED, pagesOf, summarize, visibleItems } from "../utils/propCatalog";
import { type TreeNode, treeOf } from "../utils/tree";

const route = useRoute();
const router = useRouter();
const tables = useGridsStore();

const items = ref<CatalogItem[]>([]);
const keyword = ref("");
const level = ref("");
const managedOnly = ref(false);
const collapsed = ref(new Set<string>());

// In the address, so that 主控台 can link to "what is still missing".
const status = computed<CatalogStatus | "">(() => {
  const asked = String(route.query.status ?? "");
  return asked in CATALOG_STATUS ? (asked as CatalogStatus) : "";
});

const auth = useAuthStore();
const { loading, problem, load } = useLoad(
  async () => (await api.get<CatalogItem[]>("/prop-catalog")).data,
  (data) => {
    items.value = data;
  },
);
onMounted(load);

const summary = computed(() => summarize(items.value));
const levels = computed(() => [...new Set(items.value.flatMap((i) => i.mgmt_level ?? []))]);
const nodes = computed(() =>
  treeOf(
    items.value,
    (i) => i.item_code,
    (i) => i.parent_code,
  ),
);
const shown = computed(() =>
  visibleItems(
    nodes.value,
    { keyword: keyword.value, status: status.value, level: level.value, managedOnly: managedOnly.value },
    (i) => collapsed.value.has(i.item_code),
  ),
);
const isFiltered = computed(
  () => keyword.value.trim() !== "" || status.value !== "" || level.value !== "" || managedOnly.value,
);

function showStatus(value: CatalogStatus | ""): void {
  // Clicking the chosen one again takes it off.
  const next = value === status.value ? "" : value;
  void router.replace({ query: next ? { status: next } : {} });
}

function toggle(item: CatalogItem): void {
  if (!collapsed.value.delete(item.item_code)) collapsed.value.add(item.item_code);
}

const asNode = (row: unknown): TreeNode<CatalogItem> => row as TreeNode<CatalogItem>;
const rowKey = (row: unknown): string => asNode(row).item.item_code;
</script>

<template>
  <div v-loading="loading">
    <PageHeader title="管理項目">
      點「資料頁面」看資料，點代碼看項目本身。
      <template #actions>
        <router-link :to="{ name: 'param-console.grid-detail', params: { code: 'prop_items' } }">
          <el-button>性質項目維護</el-button>
        </router-link>
      </template>
    </PageHeader>

    <LoadProblem
      :problem="problem"
      @retry="load"
    />

    <template v-if="items.length && !problem">
      <div class="status-tiles">
        <button
          type="button"
          class="status-tile"
          :class="{ 'is-chosen': !status }"
          @click="showStatus('')"
        >
          <span class="tile-value">{{ summary.managed }}</span>
          <span class="tile-label">列管預設值，完成 {{ summary.percent }}%</span>
        </button>
        <button
          v-for="s in COUNTED"
          :key="s"
          type="button"
          class="status-tile"
          :class="[`is-${s}`, { 'is-chosen': status === s, 'is-zero': !summary.counts[s] }]"
          @click="showStatus(s)"
        >
          <span class="tile-value">{{ summary.counts[s] }}</span>
          <span class="tile-label">{{ CATALOG_STATUS[s].label }}</span>
        </button>
      </div>
      <p
        v-if="status"
        class="status-help"
      >
        {{ CATALOG_STATUS[status].label }}：{{ CATALOG_STATUS[status].help }}
      </p>

      <div class="surface-card table-card">
        <div class="table-tools">
          <el-input
            v-model="keyword"
            placeholder="搜尋項目、代碼、分組…"
            clearable
            style="width: 240px"
          />
          <el-select
            v-model="level"
            placeholder="管理層級"
            clearable
            :value-on-clear="''"
            :empty-values="['']"
            style="width: 130px"
          >
            <el-option
              v-for="l in levels"
              :key="l"
              :label="l"
              :value="l"
            />
          </el-select>
          <el-checkbox v-model="managedOnly">
            只看列管預設值
          </el-checkbox>
          <span class="row-count">
            {{ isFiltered ? `找到 ${shown.length} 項（含上層）` : `共 ${items.length} 項` }}
          </span>
        </div>
        <el-table
          :data="shown"
          :row-key="rowKey"
          size="small"
          empty-text="沒有符合條件的項目"
          max-height="calc(100vh - 330px)"
        >
          <el-table-column
            label="項目"
            min-width="260"
          >
            <template #default="{ row }">
              <TreeCell
                :depth="asNode(row).depth"
                :has-children="asNode(row).hasChildren && !isFiltered"
                :collapsed="collapsed.has(asNode(row).item.item_code)"
                @toggle="toggle(asNode(row).item)"
              >
                <span
                  :class="{ 'is-managed': asNode(row).item.manages_default }"
                  :title="asNode(row).item.note ?? undefined"
                >{{ asNode(row).item.item_name }}</span>
              </TreeCell>
            </template>
          </el-table-column>
          <el-table-column
            label="代碼"
            width="110"
          >
            <template #default="{ row }">
              <router-link
                class="link-more"
                :to="{ name: 'param-console.grid-detail', params: { code: 'prop_items' }, query: { focus: asNode(row).item.item_code } }"
              >
                {{ asNode(row).item.item_code }}
              </router-link>
            </template>
          </el-table-column>
          <el-table-column
            label="類型"
            width="90"
          >
            <template #default="{ row }">
              {{ asNode(row).item.type_name }}
            </template>
          </el-table-column>
          <el-table-column
            label="管理品質"
            width="80"
            align="center"
          >
            <template #default="{ row }">
              {{ asNode(row).item.manages_quality ? "是" : "" }}
            </template>
          </el-table-column>
          <el-table-column
            label="管理預設值"
            width="90"
            align="center"
          >
            <template #default="{ row }">
              {{ asNode(row).item.manages_default ? "是" : "" }}
            </template>
          </el-table-column>
          <el-table-column
            label="管理層級"
            width="80"
            align="center"
          >
            <template #default="{ row }">
              <span :class="{ 'is-key': asNode(row).item.mgmt_level === '關鍵' }">
                {{ asNode(row).item.mgmt_level }}
              </span>
            </template>
          </el-table-column>
          <el-table-column
            label="狀態"
            width="130"
          >
            <template #default="{ row }">
              <el-tag
                v-if="asNode(row).item.status !== 'none'"
                size="small"
                disable-transitions
                :type="CATALOG_STATUS[asNode(row).item.status].tag"
                :title="CATALOG_STATUS[asNode(row).item.status].help"
              >
                {{ CATALOG_STATUS[asNode(row).item.status].label }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column
            label="啟用中"
            width="80"
            align="right"
          >
            <template #default="{ row }">
              {{ asNode(row).item.links.length ? asNode(row).item.active : "" }}
            </template>
          </el-table-column>
          <el-table-column
            label="停用"
            width="70"
            align="right"
          >
            <template #default="{ row }">
              {{ asNode(row).item.total - asNode(row).item.active || "" }}
            </template>
          </el-table-column>
          <el-table-column
            label="資料頁面"
            min-width="180"
          >
            <template #default="{ row }">
              <div
                v-for="p in pagesOf(asNode(row).item.links, tables.grids)"
                :key="p.label"
              >
                <router-link
                  v-if="p.to"
                  class="link-more"
                  :to="p.to"
                >
                  {{ p.label }}
                </router-link>
                <span v-else>{{ p.label }}</span>
                <span
                  v-if="p.problem && auth.user?.role === 'admin'"
                  class="link-problem"
                >：{{ p.problem }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column
            label="預設值分組"
            min-width="100"
            show-overflow-tooltip
          >
            <template #default="{ row }">
              {{ asNode(row).item.default_group }}
            </template>
          </el-table-column>
        </el-table>
      </div>
    </template>
    <el-empty
      v-else-if="!loading && !problem"
      description="還沒有任何性質項目，請到「性質項目維護」新增。"
    />
  </div>
</template>

<style scoped>
.status-tiles {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 12px;
  margin-bottom: 12px;
}
/* The first one has the longest text. Still in one row: the table below needs
   the height. */
@media (max-width: 1024px) {
  .status-tiles {
    grid-template-columns: auto repeat(4, 1fr);
  }
}
@media (max-width: 640px) {
  .status-tiles {
    grid-template-columns: repeat(2, 1fr);
  }
}
.status-tile {
  display: flex;
  align-items: baseline;
  gap: 10px;
  padding: 12px 16px;
  border: 1px solid transparent;
  border-left: 3px solid var(--el-color-primary-light-5);
  border-radius: var(--app-card-radius);
  background: #fff;
  box-shadow: var(--app-card-shadow);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.status-tile:hover {
  background: #fafbfe;
}
.status-tile.is-built {
  border-left-color: var(--el-color-success);
}
.status-tile.is-empty {
  border-left-color: var(--el-color-warning);
}
.status-tile.is-missing,
.status-tile.is-broken {
  border-left-color: var(--el-color-danger);
}
.status-tile.is-zero {
  border-left-color: #dfe3ea;
}
.status-tile.is-zero .tile-value {
  color: #a0a7b4;
}
.status-tile.is-chosen {
  border-color: var(--el-color-primary);
}
.tile-value {
  font-size: 22px;
  font-weight: 700;
  color: #1a2433;
}
.tile-label {
  color: #5a6478;
  font-size: 13px;
}
.status-help {
  margin: 0 0 12px;
  color: #5a6478;
  font-size: 13px;
}
.is-managed {
  font-weight: 600;
}
.is-key {
  color: #a23b2e;
  font-weight: 600;
}
.link-problem {
  color: var(--el-color-danger);
}
</style>
