<script setup lang="ts">
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, onMounted, ref, useTemplateRef } from "vue";
import { useRoute } from "vue-router";

import LoadProblem from "@/components/LoadProblem.vue";
import SaveProblem from "@/components/SaveProblem.vue";
import { useLoad } from "@/composables/useLoad";
import { useUnsavedGuard } from "@/composables/useUnsavedGuard";
import { useAuthStore } from "@/stores/auth";
import { type ApiProblem, describeError } from "@/utils/apiError";

import { api } from "../api";
import GridCell from "../components/GridCell.vue";
import HistoryLink from "../components/HistoryLink.vue";
import TreeCell from "../components/TreeCell.vue";
import { useGridTree } from "../composables/useGridTree";
import { useReveal } from "../composables/useReveal";
import { type TableRow, useTableRows } from "../composables/useTableRows";
import { useGridsStore } from "../stores/grids";
import type { GridFieldSchema, GridRowsResponse, GridSaveResult, GridSchemaResponse } from "../types";
import { type CellProblems, collectCellProblems } from "../utils/cellProblems";
import { canCut, cutProblem, cutRow, giveBack, rangeText } from "../utils/gridRange";
import {
  describeGridChanges,
  gridColumns,
  type GridRow,
  isEditable,
  isInactive,
  loadedRow,
  newRow,
  planGridSave,
  type RowFilter,
  visibleRows,
} from "../utils/gridRows";
import { NAME, treeColumns, type TreePlace } from "../utils/gridTree";
import type { SortOrder } from "../utils/sortRows";

// One component, driven entirely by console_grids/console_fields: this same
// file renders all 7 generic grid pages (退火客製、金相局部表面、盤線型體、
// 直棒型體、包裝方式、性質項目維護、R角大小). Adding an eighth later is a
// config change, not a new component -- see db/business-rules.md. The rules
// (what is a change, what is sent, which rows show) are in utils/gridRows.ts.
//
// AppLayout.vue mounts the page anew for every table, so nothing here has to
// be reset when going from one to the next.

// What somebody who edits one of these tables has to know. Kept here and not in
// console_grids.subtitle: that text describes another program, with other buttons.
const HINTS: Record<string, string> = {
  anneal_cus: "只有單一尺寸時，把尺寸填在上限，下限留白。",
  bar_form: "支數會自動計算，儲存後更新。",
  coil_form: "件重中間值會自動計算，儲存後更新。",
  packing: "新增時，代碼接著最後一號編。",
  prop_items: "新增項目時按同一列的「＋子項目」或「＋同層」，代碼和層級會自動帶入。",
};

const route = useRoute();
const auth = useAuthStore();
const tables = useGridsStore();

const gridCode = String(route.params.code ?? "");
const schema = ref<GridSchemaResponse | null>(null);
const rows = ref<GridRow[]>([]);
const saving = ref(false);
const saveProblem = ref<ApiProblem | null>(null);
const cellProblems = ref<CellProblems>(new Map());
const warnings = ref<string[]>([]);
const filter = ref<RowFilter>({ keyword: "", activeOnly: false, sortColumn: null, sortOrder: null });
/** The row another page linked to, and what it said was its key if there is no such row. */
const focusUid = ref<number | null>(null);
const focusMissing = ref("");

const { loading, problem, load } = useLoad(
  async () => {
    const [schemaResp, rowsResp] = await Promise.all([
      api.get<GridSchemaResponse>(`/grids/${gridCode}/schema`),
      api.get<GridRowsResponse>(`/grids/${gridCode}`),
    ]);
    return { schema: schemaResp.data, rows: rowsResp.data.rows };
  },
  (data) => {
    schema.value = data.schema;
    rows.value = data.rows.map(loadedRow);
    saveProblem.value = null;
    cellProblems.value = new Map();
  },
);
const reveal = useReveal(useTemplateRef("tableCard"));

onMounted(async () => {
  const key = String(route.query.focus ?? "");
  if (!(await load()) || !key) return;
  const linked = rows.value.find((r) => r.loaded?._record_key === key);
  if (!linked) {
    focusMissing.value = key;
    return;
  }
  focusUid.value = linked.uid;
  void reveal(`.row-${linked.uid}`, { focus: false });
});

const fields = computed<GridFieldSchema[]>(() => schema.value?.fields ?? []);
const tableName = computed(() => tables.grids.find((g) => g.grid_code === gridCode)?.table_name ?? "");
const tree = useGridTree(fields, rows, filter);
const { isTree } = tree;
const columns = computed(() => {
  const all = gridColumns(fields.value, rows.value);
  return isTree.value ? treeColumns(all) : all;
});
// Sorted by a column, the levels no longer mean anything.
const showsTree = computed(() => isTree.value && !filter.value.sortOrder);
const shownRows = useTableRows(() =>
  showsTree.value ? tree.shown() : visibleRows(fields.value, rows.value, filter.value),
);
const hasStatus = computed(() => fields.value.some((f) => f.data_type === "A"));
const range = computed(() => schema.value?.size_range ?? null);
const hasNewRows = computed(() => rows.value.some((r) => r.loaded === null));
const changes = computed(() => describeGridChanges(fields.value, rows.value));

const { confirmDiscard } = useUnsavedGuard(() => changes.value);

// el-table hands what it was given back to its slots and callbacks untyped.
const asRow = (item: unknown): GridRow => (item as TableRow<GridRow>).row;

function rowClass({ row }: { row: unknown }): string {
  const r = asRow(row);
  const state = r.loaded === null ? "row-new" : isInactive(r) ? "row-inactive" : "";
  return `row-${r.uid} ${state} ${r.uid === focusUid.value ? "row-focus" : ""}`;
}

function onSort({ prop, order }: { prop: string | null; order: SortOrder }): void {
  filter.value.sortColumn = prop;
  filter.value.sortOrder = order;
}

function addRow(): void {
  const row = newRow(fields.value);
  rows.value.push(row);
  void reveal(`.row-${row.uid}`);
}

function addToTree(from: GridRow, place: TreePlace): void {
  const row = tree.add(from, place);
  if (row) void reveal(`.row-${row.uid} .tree-cell`);
}

async function onCut(row: GridRow): Promise<void> {
  const columns = range.value;
  if (!columns) return;
  let at: string;
  try {
    const answer = await ElMessageBox.prompt(
      `在哪個尺寸把 ${rangeText(columns, row)} 切成兩段？這個數值算在下面那一段，新的一段先沿用這一筆的內容。`,
      "插入分段點",
      {
        inputPlaceholder: "例如 12",
        inputValidator: (typed) => cutProblem(fields.value, columns, row, typed ?? "") || true,
        confirmButtonText: "插入",
        cancelButtonText: "取消",
      },
    );
    at = answer.value;
  } catch {
    return;
  }
  const created = cutRow(fields.value, columns, rows.value, row, at);
  ElMessage.success(`已切成 ${rangeText(columns, row)} 和 ${rangeText(columns, created)}，確認後按「儲存」。`);
  void reveal(`.row-${created.uid}`, { focus: false });
}

function onRemove(row: GridRow): void {
  if (range.value) giveBack(range.value, rows.value, row);
  tree.removeNew(row);
}

async function onSave(): Promise<void> {
  const plan = planGridSave(fields.value, rows.value);
  if (plan.rows.length === 0) return;
  saving.value = true;
  saveProblem.value = null;
  warnings.value = [];
  try {
    const { data } = await api.post<GridSaveResult>(`/grids/${gridCode}`, { rows: plan.rows });
    ElMessage.success(`已儲存：新增 ${data.inserted} 筆、修改 ${data.updated} 筆。`);
    warnings.value = data.warnings;
    await load();
  } catch (err) {
    saveProblem.value = describeError(err);
    cellProblems.value = collectCellProblems(
      saveProblem.value.issues,
      plan.uids,
      (uid, column) => rows.value.find((r) => r.uid === uid)?.values[column],
    );
    void reveal(".edit-cell.is-wrong");
  } finally {
    saving.value = false;
  }
}

async function onDiscard(): Promise<void> {
  if (await confirmDiscard()) await load();
}
</script>

<template>
  <div v-loading="loading">
    <LoadProblem
      :problem="problem"
      @retry="load"
    />
    <template v-if="schema && !problem">
      <div class="page-header">
        <div>
          <h2>{{ schema.title }}</h2>
          <p class="page-hint">
            <template v-if="auth.canEdit">
              有輸入框的欄位可以直接修改，* 為必填；改完要按「儲存」。
              {{ HINTS[gridCode] }}
            </template>
            點「最後修改時間」可以看那一筆的修改紀錄。
          </p>
        </div>
        <div
          v-if="auth.canEdit"
          class="page-actions"
        >
          <el-button @click="addRow">
            新增一列
          </el-button>
          <el-button
            :disabled="!changes"
            @click="onDiscard"
          >
            放棄修改
          </el-button>
          <el-button
            type="primary"
            :disabled="!changes"
            :loading="saving"
            @click="onSave"
          >
            {{ changes ? `儲存（${changes}）` : "儲存" }}
          </el-button>
        </div>
      </div>

      <SaveProblem
        :problem="saveProblem"
        @reload="load"
      />
      <el-alert
        v-if="focusMissing"
        type="warning"
        show-icon
        :title="`找不到「${focusMissing}」，可能已經改名或刪除。`"
        class="notice"
        @close="focusMissing = ''"
      />
      <el-alert
        v-if="warnings.length"
        type="info"
        show-icon
        title="已儲存。另外請留意："
        class="notice"
        @close="warnings = []"
      >
        <ul>
          <li
            v-for="w in warnings"
            :key="w"
          >
            {{ w }}
          </li>
        </ul>
      </el-alert>

      <div
        ref="tableCard"
        class="surface-card table-card"
      >
        <div class="table-tools">
          <el-input
            v-model="filter.keyword"
            placeholder="搜尋這張表…"
            clearable
            style="width: 260px"
          />
          <el-checkbox
            v-if="hasStatus"
            v-model="filter.activeOnly"
          >
            只看啟用中
          </el-checkbox>
          <span v-if="showsTree && !filter.keyword">
            <el-button
              link
              type="primary"
              @click="tree.expandAll"
            >
              全部展開
            </el-button>
            <el-button
              link
              type="primary"
              @click="tree.collapseAll"
            >
              全部收合
            </el-button>
          </span>
          <span class="row-count">
            {{ shownRows.length === rows.length ? `共 ${rows.length} 筆` : `顯示 ${shownRows.length}／${rows.length} 筆` }}
          </span>
        </div>
        <el-table
          :data="shownRows"
          row-key="uid"
          :row-class-name="rowClass"
          size="small"
          border
          :empty-text="rows.length ? '沒有符合條件的資料' : '還沒有任何資料'"
          max-height="calc(100vh - 290px)"
          style="width: 100%"
          @sort-change="onSort"
        >
          <el-table-column
            v-for="{ field, width, pinned } in columns"
            :key="field.column_name"
            :prop="field.column_name"
            :label="field.is_required && auth.canEdit ? `${field.label} *` : field.label"
            :min-width="width"
            :fixed="pinned ? 'left' : undefined"
            sortable="custom"
          >
            <template #default="{ row }">
              <HistoryLink
                v-if="field.column_name === 'updated_at' && asRow(row).loaded"
                :table="tableName"
                :record-key="String(asRow(row).loaded?._record_key)"
                :at="String(asRow(row).loaded?.updated_at ?? '')"
              />
              <TreeCell
                v-else-if="showsTree && field.column_name === NAME"
                :depth="tree.nodeOf.value.get(asRow(row).uid)?.depth ?? 1"
                :has-children="!filter.keyword && !!tree.nodeOf.value.get(asRow(row).uid)?.hasChildren"
                :collapsed="tree.isCollapsed(asRow(row))"
                @toggle="tree.toggle(asRow(row))"
              >
                <GridCell
                  :field="field"
                  :row="asRow(row)"
                  :editable="auth.canEdit && isEditable(field, asRow(row))"
                  :problems="cellProblems"
                />
              </TreeCell>
              <GridCell
                v-else
                :field="field"
                :row="asRow(row)"
                :editable="auth.canEdit && isEditable(field, asRow(row))"
                :problems="cellProblems"
                @edited="tree.onEdited(asRow(row), field.column_name)"
              />
            </template>
          </el-table-column>
          <el-table-column
            v-if="auth.canEdit && (isTree || range || hasNewRows)"
            label=""
            :width="(isTree ? 128 : range ? 96 : 24) + (hasNewRows ? 40 : 0)"
            fixed="right"
          >
            <template #default="{ row }">
              <template v-if="isTree">
                <button
                  type="button"
                  class="row-action"
                  title="在這個項目底下新增一筆"
                  @click="addToTree(asRow(row), 'child')"
                >
                  ＋子項目
                </button>
                <button
                  type="button"
                  class="row-action"
                  title="新增一筆和這個項目同一層的"
                  @click="addToTree(asRow(row), 'sibling')"
                >
                  ＋同層
                </button>
              </template>
              <button
                v-if="canCut(range, asRow(row))"
                type="button"
                class="row-action"
                title="把這一筆的尺寸範圍切成兩段"
                @click="onCut(asRow(row))"
              >
                插入分段點
              </button>
              <button
                v-if="asRow(row).loaded === null"
                type="button"
                class="row-action is-danger"
                @click="onRemove(asRow(row))"
              >
                移除
              </button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </template>
  </div>
</template>
