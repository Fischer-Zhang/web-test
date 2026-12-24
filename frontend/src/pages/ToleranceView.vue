<script setup lang="ts">
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, h, onMounted, ref, useTemplateRef } from "vue";
import { useRoute } from "vue-router";

import { apiClient } from "@/api/client";
import HistoryLink from "@/components/HistoryLink.vue";
import LoadProblem from "@/components/LoadProblem.vue";
import SaveProblem from "@/components/SaveProblem.vue";
import ToleranceCell from "@/components/ToleranceCell.vue";
import ToleranceMergeDialog from "@/components/ToleranceMergeDialog.vue";
import ToleranceSplitDialog from "@/components/ToleranceSplitDialog.vue";
import { useLoad } from "@/composables/useLoad";
import { useReveal } from "@/composables/useReveal";
import { type TableRow, useTableRows } from "@/composables/useTableRows";
import { useUnsavedGuard } from "@/composables/useUnsavedGuard";
import { useAuthStore } from "@/stores/auth";
import type { ToleranceSaveResult, ToleranceSegmentListItem } from "@/types/api";
import { type ApiProblem, describeError } from "@/utils/apiError";
import { type CellProblems, collectCellProblems } from "@/utils/cellProblems";
import type { SortOrder } from "@/utils/sortRows";
import {
  applyMerge,
  applySplit,
  cellValue,
  describeDeletion,
  describeDeletions,
  describeToleranceChanges,
  groupLabel,
  loadedSegment,
  newSegment,
  planToleranceSave,
  removeNewRow,
  restoreRow,
  type ToleranceFilter,
  type ToleranceRow,
  visibleTolerances,
} from "@/utils/toleranceRows";
import { formatSize, listGroups, type MergeOption, planMerge, type SplitPlan } from "@/utils/toleranceSplit";

// The rules (what is a change, what is sent, how a merge is undone) are in
// utils/toleranceRows.ts and utils/toleranceSplit.ts. Splitting, merging and
// deleting only change the rows on this page; 儲存變更 stores all of it in one
// all-or-nothing batch.

const FIXED_COLUMNS = [
  { column: "code", label: "代碼", width: 104, sortable: true },
  { column: "shape", label: "形狀", width: 88, sortable: false },
  { column: "shape_param", label: "參數", width: 84, sortable: false },
  { column: "size_gt", label: "尺寸下界", width: 92, sortable: true },
  { column: "size_le", label: "尺寸上界", width: 92, sortable: true },
];

const route = useRoute();
const auth = useAuthStore();

const processStates = ref<string[]>([]);
const rows = ref<ToleranceRow[]>([]);
const saving = ref(false);
const saveProblem = ref<ApiProblem | null>(null);
const cellProblems = ref<CellProblems>(new Map());
const filter = ref<ToleranceFilter>({ group: "", keyword: "", sortColumn: null, sortOrder: null });
const splitOpen = ref(false);
const mergeTarget = ref<ToleranceRow | null>(null);
/** The segment another page linked to, and its code if there is no such. */
const focusUid = ref<number | null>(null);
const focusMissing = ref("");

const { loading, problem, load } = useLoad(
  async () => {
    const [states, segments] = await Promise.all([
      apiClient.get<string[]>("/lookups/process-states"),
      apiClient.get<ToleranceSegmentListItem[]>("/tolerances"),
    ]);
    return { states: states.data, segments: segments.data };
  },
  (data) => {
    processStates.value = data.states;
    rows.value = data.segments.map((s) => loadedSegment(s, data.states));
    saveProblem.value = null;
    cellProblems.value = new Map();
  },
);

const reveal = useReveal(useTemplateRef("tableCard"));

onMounted(async () => {
  const code = String(route.query.focus ?? "");
  if (!(await load()) || code === "") return;
  const linked = rows.value.find((r) => r.loaded?.code === code);
  if (!linked) {
    focusMissing.value = code;
    return;
  }
  focusUid.value = linked.uid;
  void reveal(`.row-${linked.uid}`, { focus: false });
});

const groups = computed(() => listGroups(rows.value.flatMap((r) => (r.loaded ? [r.loaded] : []))).map(groupLabel));
const shownRows = useTableRows(() => visibleTolerances(rows.value, filter.value));
const changes = computed(() => describeToleranceChanges(rows.value));

const { confirmDiscard } = useUnsavedGuard(() => changes.value);

// el-table hands what it was given back to its slots and callbacks untyped.
const asRow = (item: unknown): ToleranceRow => (item as TableRow<ToleranceRow>).row;

function rowClass({ row }: { row: unknown }): string {
  const { uid, deleted, loaded } = asRow(row);
  const state = deleted ? "row-deleted" : loaded === null ? "row-new" : uid === focusUid.value ? "row-focus" : "";
  return `row-${uid} ${state}`;
}

function onSort({ prop, order }: { prop: string | null; order: SortOrder }): void {
  filter.value.sortColumn = prop;
  filter.value.sortOrder = order;
}

// ---- adding, splitting, merging, deleting ----------------------------------

function addRow(): void {
  const row = newSegment(processStates.value);
  rows.value.push(row);
  void reveal(`.row-${row.uid}`);
}

function onSplit(target: ToleranceRow, plan: SplitPlan, code: string): void {
  const created = applySplit(rows.value, target, plan, code);
  ElMessage.success(
    `已在 ${formatSize(plan.at)} 把 ${target.code} 切成兩段，新段 ${code} 的公差值先沿用 ${target.code}。確認後按「儲存變更」。`,
  );
  void reveal(`.row-${created.uid}`, { focus: false });
}

function onMerge(option: MergeOption<ToleranceRow>, keep: ToleranceRow): void {
  mergeTarget.value = null;
  applyMerge(option, keep);
  ElMessage.success(`已合併成 ${keep.code}，確認後按「儲存變更」。`);
}

async function onDelete(row: ToleranceRow): Promise<void> {
  const others = rows.value.filter((r) => !r.deleted);
  const lines = [
    describeDeletion(rows.value, row),
    planMerge(others, row).length ? "如果只是要併到相鄰的段，請改用「合併」。" : "",
    "按「儲存變更」之前都可以還原。",
  ].filter(Boolean);
  try {
    await ElMessageBox.confirm(
      h(
        "div",
        lines.map((line) => h("p", { style: "margin: 0 0 6px" }, line)),
      ),
      `刪除公差段 ${row.loaded?.code}`,
      { type: "warning", confirmButtonText: "標記刪除", cancelButtonText: "取消", autofocus: false },
    );
  } catch {
    return;
  }
  row.deleted = true;
}

function onRestore(row: ToleranceRow): void {
  const untouched = restoreRow(rows.value, row);
  if (untouched.length) {
    ElMessage.warning(`${untouched.join("、")} 的尺寸範圍在合併之後又改過，沒有跟著還原，請自行確認。`);
  }
}

function onRemove(row: ToleranceRow): void {
  rows.value = removeNewRow(rows.value, row);
}

// ---- saving ----------------------------------------------------------------

async function confirmDeletions(): Promise<boolean> {
  const lines = describeDeletions(rows.value);
  if (lines.length === 0) return true;
  try {
    await ElMessageBox.confirm(
      h(
        "ul",
        { style: "margin: 0; padding-left: 18px" },
        lines.map((line) => h("li", line)),
      ),
      `這次儲存會刪除 ${lines.length} 段公差`,
      { type: "warning", confirmButtonText: "刪除並儲存", cancelButtonText: "取消", autofocus: false },
    );
    return true;
  } catch {
    return false;
  }
}

async function onSave(): Promise<void> {
  const plan = planToleranceSave(rows.value);
  if (!(await confirmDeletions())) return;
  saving.value = true;
  saveProblem.value = null;
  try {
    const { data } = await apiClient.put<ToleranceSaveResult>("/tolerances", {
      segments: plan.segments,
      deleted: plan.deleted,
    });
    ElMessage.success(`已儲存：新增 ${data.inserted} 段、修改 ${data.updated} 段、刪除 ${data.deleted} 段。`);
    await load();
  } catch (err) {
    saveProblem.value = describeError(err);
    cellProblems.value = collectCellProblems(saveProblem.value.issues, plan.uids, (uid, column) => {
      const row = rows.value.find((r) => r.uid === uid);
      return row && cellValue(row, column);
    });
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
    <template v-if="processStates.length && !problem">
      <div class="page-header">
        <div>
          <h2>公差清單</h2>
          <p class="page-hint">
            尺寸範圍是「下界 &lt; 尺寸 ≤ 上界」，同一組（形狀＋參數）的範圍不可重疊。
            <template v-if="auth.canEdit">
              要把一段切成兩段，用「插入分段點」；要接成一段，用該列的「合併」。
            </template>
            點「最後修改時間」可以看那一段的修改紀錄。
          </p>
        </div>
        <div
          v-if="auth.canEdit"
          class="page-actions"
        >
          <el-button
            :disabled="saving || groups.length === 0"
            @click="splitOpen = true"
          >
            插入分段點
          </el-button>
          <el-button @click="addRow">
            新增一段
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
            {{ changes ? `儲存變更（${changes}）` : "儲存變更" }}
          </el-button>
        </div>
      </div>

      <el-alert
        v-if="focusMissing"
        type="info"
        show-icon
        :title="`找不到「${focusMissing}」，可能已經改名或刪除。`"
        class="notice"
        @close="focusMissing = ''"
      />
      <SaveProblem
        :problem="saveProblem"
        @reload="load"
      />

      <div
        ref="tableCard"
        class="surface-card table-card"
      >
        <div class="table-tools">
          <el-select
            v-model="filter.group"
            placeholder="全部形狀"
            clearable
            :value-on-clear="''"
            :empty-values="['']"
            style="width: 180px"
          >
            <el-option
              v-for="g in groups"
              :key="g"
              :label="g"
              :value="g"
            />
          </el-select>
          <el-input
            v-model="filter.keyword"
            placeholder="搜尋代碼，或輸入尺寸找出涵蓋它的段"
            clearable
            style="width: 300px"
          />
          <span class="row-count">
            {{ shownRows.length === rows.length ? `共 ${rows.length} 段` : `顯示 ${shownRows.length}／${rows.length} 段` }}
          </span>
        </div>
        <el-table
          :data="shownRows"
          row-key="uid"
          :row-class-name="rowClass"
          size="small"
          border
          :empty-text="rows.length ? '沒有符合條件的公差段' : '還沒有任何公差段'"
          max-height="calc(100vh - 290px)"
          style="width: 100%"
          @sort-change="onSort"
        >
          <el-table-column
            v-for="c in FIXED_COLUMNS"
            :key="c.column"
            :prop="c.column"
            :label="c.label"
            :width="c.width"
            :sortable="c.sortable ? 'custom' : false"
            fixed="left"
          >
            <template #default="{ row }">
              <ToleranceCell
                :row="asRow(row)"
                :column="c.column"
                :label="c.label"
                :editable="auth.canEdit"
                :problems="cellProblems"
              />
            </template>
          </el-table-column>
          <el-table-column
            v-for="state in processStates"
            :key="state"
            :label="state"
          >
            <el-table-column
              v-for="side in [
                { column: `${state}.tol_minus`, label: '(-)' },
                { column: `${state}.tol_plus`, label: '(+)' },
              ]"
              :key="side.column"
              :label="side.label"
              min-width="76"
            >
              <template #default="{ row }">
                <ToleranceCell
                  :row="asRow(row)"
                  :column="side.column"
                  :label="`${state}${side.label}`"
                  :editable="auth.canEdit"
                  :problems="cellProblems"
                />
              </template>
            </el-table-column>
          </el-table-column>
          <el-table-column
            label="最後修改者"
            min-width="96"
            show-overflow-tooltip
          >
            <template #default="{ row }">
              {{ asRow(row).updated_by }}
            </template>
          </el-table-column>
          <el-table-column
            prop="updated_at"
            label="最後修改時間"
            width="160"
            sortable="custom"
          >
            <template #default="{ row }">
              <HistoryLink
                v-if="asRow(row).loaded"
                table="tolerance_segments"
                :record-key="asRow(row).loaded!.code"
                :at="asRow(row).updated_at"
              />
            </template>
          </el-table-column>
          <el-table-column
            v-if="auth.canEdit"
            label=""
            width="104"
            fixed="right"
          >
            <template #default="{ row }">
              <el-button
                v-if="asRow(row).deleted"
                link
                type="primary"
                size="small"
                @click="onRestore(asRow(row))"
              >
                還原
              </el-button>
              <el-button
                v-else-if="asRow(row).loaded === null"
                link
                type="danger"
                size="small"
                @click="onRemove(asRow(row))"
              >
                移除
              </el-button>
              <template v-else>
                <el-button
                  link
                  type="primary"
                  size="small"
                  @click="mergeTarget = asRow(row)"
                >
                  合併
                </el-button>
                <el-button
                  link
                  type="danger"
                  size="small"
                  @click="onDelete(asRow(row))"
                >
                  刪除
                </el-button>
              </template>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <ToleranceSplitDialog
        v-model:open="splitOpen"
        :rows="rows"
        @confirm="onSplit"
      />
      <ToleranceMergeDialog
        :rows="rows"
        :target="mergeTarget"
        :states="processStates"
        @confirm="onMerge"
        @close="mergeTarget = null"
      />
    </template>
  </div>
</template>
