<script setup lang="ts">
import type { AxiosError } from "axios";
import { ElMessage } from "element-plus";
import { computed, nextTick, onMounted, reactive, ref, watch } from "vue";

import { apiClient } from "@/api/client";
import type {
  ToleranceErrorDetail,
  ToleranceSaveResult,
  ToleranceSegmentListItem,
  ToleranceSegmentSavePayload,
  ToleranceValuePayload,
} from "@/types/api";
import { formatDateTime } from "@/utils/format";
import {
  codeProblem,
  describeRange,
  findLowerNeighbor,
  formatSize,
  listGroups,
  planSplit,
  suggestCode,
} from "@/utils/toleranceSplit";

type CellPair = { tol_minus: number | null; tol_plus: number | null };

interface ToleranceRow {
  id: number | null;
  isNew: boolean;
  // Set by "插入分段點" (and dropped by any reload): which side of a pending
  // split this row is, so the page can show what is cut but not yet saved.
  mark: "split-cut" | "split-new" | null;
  version: number | null;
  code: string;
  shape: string;
  shape_param: string;
  size_gt: number | null;
  size_le: number | null;
  updated_by: string;
  updated_at: string;
  cells: Record<string, CellPair>;
  _snapshot: {
    code: string;
    shape: string;
    shape_param: string;
    size_gt: number | null;
    size_le: number | null;
    cells: Record<string, CellPair>;
  } | null;
}

const processStates = ref<string[]>([]);
const rows = ref<ToleranceRow[]>([]);
const loading = ref(true);
const saving = ref(false);
const saveErrors = ref<string[]>([]);
const saveConflict = ref<{ conflicts: string[]; duplicates: string[] } | null>(null);

function blankCells(): Record<string, CellPair> {
  const cells: Record<string, CellPair> = {};
  for (const state of processStates.value) cells[state] = { tol_minus: null, tol_plus: null };
  return cells;
}

function cellsFromValues(values: ToleranceValuePayload[]): Record<string, CellPair> {
  const cells = blankCells();
  for (const v of values) cells[v.process_state] = { tol_minus: v.tol_minus, tol_plus: v.tol_plus };
  return cells;
}

function cloneCells(cells: Record<string, CellPair>): Record<string, CellPair> {
  const out: Record<string, CellPair> = {};
  for (const state of processStates.value) out[state] = { ...cells[state] };
  return out;
}

function blankRow(): ToleranceRow {
  return {
    id: null,
    isNew: true,
    mark: null,
    version: null,
    code: "",
    shape: "",
    shape_param: "",
    size_gt: null,
    size_le: null,
    updated_by: "",
    updated_at: "",
    cells: blankCells(),
    _snapshot: null,
  };
}

function fromServer(item: ToleranceSegmentListItem): ToleranceRow {
  const cells = cellsFromValues(item.values);
  return {
    id: item.id,
    isNew: false,
    mark: null,
    version: item.version,
    code: item.code,
    shape: item.shape,
    shape_param: item.shape_param,
    size_gt: item.size_gt,
    size_le: item.size_le,
    updated_by: item.updated_by,
    updated_at: item.updated_at,
    cells,
    _snapshot: {
      code: item.code,
      shape: item.shape,
      shape_param: item.shape_param,
      size_gt: item.size_gt,
      size_le: item.size_le,
      cells: cloneCells(cells),
    },
  };
}

async function load(): Promise<void> {
  loading.value = true;
  saveErrors.value = [];
  saveConflict.value = null;
  try {
    const [statesResp, rowsResp] = await Promise.all([
      apiClient.get<string[]>("/lookups/process-states"),
      apiClient.get<ToleranceSegmentListItem[]>("/tolerances"),
    ]);
    processStates.value = statesResp.data;
    rows.value = rowsResp.data.map(fromServer);
  } finally {
    loading.value = false;
  }
}

const tableCardRef = ref<HTMLElement | null>(null);

// The table body scrolls on its own (max-height), so a row added at the end
// or in the middle is easily out of sight: bring it into view.
async function scrollToRow(index: number, options: { focus?: boolean } = {}): Promise<void> {
  await nextTick();
  const tr = tableCardRef.value?.querySelectorAll<HTMLElement>(
    ".el-table__body-wrapper tbody tr.el-table__row",
  )[index];
  if (!tr) return;
  tr.scrollIntoView({ block: "center", behavior: "smooth" });
  if (options.focus) tr.querySelector<HTMLInputElement>("input")?.focus({ preventScroll: true });
}

function addRow(): void {
  rows.value.push(blankRow());
  void scrollToRow(rows.value.length - 1, { focus: true });
}

// Removing a segment that "插入分段點" split off must hand its range back to
// the segment right below it -- otherwise that range would be left covered by
// nothing, while the lower segment still ends where the removed one began.
function giveRangeBackToLowerNeighbor(removed: ToleranceRow): void {
  const lowerIndex = findLowerNeighbor(rows.value, removed);
  if (lowerIndex === -1) return;
  const lower = rows.value[lowerIndex];
  lower.size_le = removed.size_le;
  // No other split-off segment still starts where this one now ends: the
  // lower segment is no longer a pending cut.
  const stillCut = rows.value.some(
    (r) => r !== removed && r.mark === "split-new" && findLowerNeighbor(rows.value, r) === lowerIndex,
  );
  if (lower.mark === "split-cut" && !stillCut) lower.mark = null;
}

// el-table hands its slots the row as a loosely typed record.
function removeNewRow(row: Record<string, unknown>): void {
  const target = row as unknown as ToleranceRow;
  if (target.mark === "split-new") giveRangeBackToLowerNeighbor(target);
  rows.value = rows.value.filter((r) => r !== row);
}

function rowClassName({ row }: { row: ToleranceRow }): string {
  if (row.mark === "split-new") return "row-split-new";
  if (row.mark === "split-cut") return "row-split-cut";
  return "";
}

const hasSplitMarks = computed(() => rows.value.some((r) => r.mark !== null));

// ---- 插入分段點 ------------------------------------------------------------
// The user gives one number; planSplit() (utils/toleranceSplit.ts) finds the
// segment that contains it. Applying the plan only edits this page's rows --
// the cut segment keeps the lower half (same id/version/code, smaller
// size_le), a new unsaved row takes the upper half with a copy of the same
// tolerance values -- and the usual 儲存變更 sends both in one all-or-nothing
// batch, so it is previewable, can be discarded, and is covered by the
// existing per-segment version lock.

const splitDialogOpen = ref(false);
const splitForm = reactive<{ shape: string; shape_param: string; at: number | null; code: string }>({
  shape: "",
  shape_param: "",
  at: null,
  code: "",
});
// Once the user types their own code, stop overwriting it with suggestions.
const splitCodeEdited = ref(false);

const groups = computed(() => listGroups(rows.value));
const shapeOptions = computed(() => [...new Set(groups.value.map((g) => g.shape))]);
const paramOptions = computed(() =>
  groups.value.filter((g) => g.shape === splitForm.shape).map((g) => g.shape_param),
);
const splitPlan = computed(() => planSplit(rows.value, splitForm.shape, splitForm.shape_param, splitForm.at));
const splitCodeError = computed(() => codeProblem(splitForm.code, rows.value));

// What the dialog's preview shows: null until a number is entered.
const splitPreview = computed(() => {
  const plan = splitPlan.value;
  if (!plan.ok) return null;
  return {
    code: plan.code,
    original: describeRange(plan.original),
    lower: describeRange(plan.lower),
    upper: describeRange(plan.upper),
  };
});
const splitProblem = computed(() => {
  const plan = splitPlan.value;
  return splitForm.at === null || plan.ok ? "" : plan.message;
});
const canConfirmSplit = computed(() => splitPlan.value.ok && splitCodeError.value === null);

watch(
  () => splitForm.shape,
  () => {
    if (!paramOptions.value.includes(splitForm.shape_param)) {
      splitForm.shape_param = paramOptions.value[0] ?? "";
    }
  },
);
watch([() => splitForm.shape, () => splitForm.shape_param], () => {
  if (!splitCodeEdited.value) splitForm.code = suggestCode(rows.value, splitForm.shape, splitForm.shape_param);
});

function openSplitDialog(): void {
  const first = groups.value[0];
  splitForm.shape = first?.shape ?? "";
  splitForm.shape_param = first?.shape_param ?? "";
  splitForm.at = null;
  splitCodeEdited.value = false;
  splitForm.code = suggestCode(rows.value, splitForm.shape, splitForm.shape_param);
  splitDialogOpen.value = true;
}

// Wired to Enter with `.prevent` on purpose: closing the dialog hands focus back
// to the 插入分段點 button *before* the same keystroke's keypress fires, which
// would "press" that button and pop the dialog straight back open.
function confirmSplit(): void {
  const plan = splitPlan.value;
  if (!plan.ok || splitCodeError.value !== null) return;

  const cut = rows.value[plan.index];
  const created = blankRow();
  created.code = splitForm.code.trim();
  created.shape = cut.shape;
  created.shape_param = cut.shape_param;
  created.size_gt = plan.upper.size_gt;
  created.size_le = plan.upper.size_le;
  created.cells = cloneCells(cut.cells);
  created.mark = "split-new";

  cut.size_le = plan.lower.size_le;
  cut.mark = "split-cut";
  rows.value.splice(plan.index + 1, 0, created);

  splitDialogOpen.value = false;
  ElMessage.success(
    `已在 ${formatSize(plan.at)} 把 ${cut.code} 切成兩段，新段 ${created.code} 的公差值先沿用 ${cut.code}。確認後按「儲存變更」。`,
  );
  void scrollToRow(plan.index + 1);
}

function cellPairEqual(a: CellPair, b: CellPair): boolean {
  return a.tol_minus === b.tol_minus && a.tol_plus === b.tol_plus;
}

function buildValues(cells: Record<string, CellPair>): ToleranceValuePayload[] {
  const out: ToleranceValuePayload[] = [];
  for (const state of processStates.value) {
    const c = cells[state];
    if (c.tol_minus !== null && c.tol_plus !== null) {
      out.push({ process_state: state, tol_minus: c.tol_minus, tol_plus: c.tol_plus });
    }
  }
  return out;
}

function buildSaveSegments(): ToleranceSegmentSavePayload[] {
  const out: ToleranceSegmentSavePayload[] = [];
  for (const row of rows.value) {
    if (row.isNew) {
      const hasAnything =
        row.code !== "" ||
        row.shape !== "" ||
        row.shape_param !== "" ||
        row.size_gt !== null ||
        row.size_le !== null ||
        processStates.value.some((s) => row.cells[s].tol_minus !== null || row.cells[s].tol_plus !== null);
      if (!hasAnything) continue;
      out.push({
        id: null,
        version: null,
        code: row.code,
        shape: row.shape,
        shape_param: row.shape_param,
        size_gt: row.size_gt ?? 0,
        size_le: row.size_le ?? 0,
        values: buildValues(row.cells),
      });
      continue;
    }

    if (!row._snapshot) continue;
    const snap = row._snapshot;
    const changed =
      row.code !== snap.code ||
      row.shape !== snap.shape ||
      row.shape_param !== snap.shape_param ||
      row.size_gt !== snap.size_gt ||
      row.size_le !== snap.size_le ||
      processStates.value.some((s) => !cellPairEqual(row.cells[s], snap.cells[s]));
    if (!changed) continue;

    out.push({
      id: row.id,
      version: row.version,
      code: row.code,
      shape: row.shape,
      shape_param: row.shape_param,
      size_gt: row.size_gt ?? 0,
      size_le: row.size_le ?? 0,
      values: buildValues(row.cells),
    });
  }
  return out;
}

function findHalfFilledCellErrors(): string[] {
  const errors: string[] = [];
  rows.value.forEach((row, idx) => {
    const label = row.code || `第 ${idx + 1} 列`;
    for (const state of processStates.value) {
      const c = row.cells[state];
      const minusFilled = c.tol_minus !== null;
      const plusFilled = c.tol_plus !== null;
      if (minusFilled !== plusFilled) {
        errors.push(`‧${label}：「${state}」的 (-) 和 (+) 要嘛兩個都填，要嘛兩個都留空`);
      }
    }
  });
  return errors;
}

async function onSave(): Promise<void> {
  saveErrors.value = [];
  saveConflict.value = null;

  const halfFilledErrors = findHalfFilledCellErrors();
  if (halfFilledErrors.length > 0) {
    saveErrors.value = halfFilledErrors;
    return;
  }

  const segments = buildSaveSegments();
  if (segments.length === 0) {
    ElMessage.info("沒有任何變更。");
    return;
  }
  saving.value = true;
  try {
    const resp = await apiClient.put<ToleranceSaveResult>("/tolerances", { segments });
    ElMessage.success(`已儲存：新增 ${resp.data.inserted} 段、修改 ${resp.data.updated} 段。`);
    await load();
  } catch (err) {
    const axiosErr = err as AxiosError<{ detail?: ToleranceErrorDetail }>;
    const detail = axiosErr.response?.data?.detail;
    if (axiosErr.response?.status === 422 && detail?.errors) {
      saveErrors.value = detail.errors;
    } else if (axiosErr.response?.status === 409 && detail) {
      saveConflict.value = { conflicts: detail.conflicts ?? [], duplicates: detail.duplicates ?? [] };
    } else {
      ElMessage.error("儲存失敗，請稍後再試。");
    }
  } finally {
    saving.value = false;
  }
}

async function onDiscard(): Promise<void> {
  await load();
}

onMounted(load);
</script>

<template>
  <div v-loading="loading">
    <div class="page-header">
      <div>
        <h2>公差清單</h2>
        <p class="page-hint">
          每一段公差（形狀＋參數＋尺寸範圍）整段鎖版本；存檔時整批比對，任何一段衝突就整批不儲存。
          要在某個尺寸再細分一段，用「插入分段點」，只要輸入一個數值。
        </p>
      </div>
      <div class="page-actions">
        <el-button
          :disabled="loading || saving || groups.length === 0"
          @click="openSplitDialog"
        >
          插入分段點
        </el-button>
        <el-button @click="addRow">
          新增一段
        </el-button>
        <el-button @click="onDiscard">
          放棄修改
        </el-button>
        <el-button
          type="primary"
          :loading="saving"
          @click="onSave"
        >
          儲存變更
        </el-button>
      </div>
    </div>

    <el-alert
      v-if="saveErrors.length"
      type="error"
      show-icon
      title="請修正以下問題後再儲存："
      class="save-alert"
    >
      <ul>
        <li
          v-for="(e, i) in saveErrors"
          :key="i"
        >
          {{ e }}
        </li>
      </ul>
    </el-alert>

    <el-alert
      v-if="saveConflict && saveConflict.conflicts.length"
      type="warning"
      show-icon
      title="以下公差段在你編輯期間已被其他人修改，這次整批沒有儲存任何資料："
      class="save-alert"
    >
      <ul>
        <li
          v-for="(c, i) in saveConflict.conflicts"
          :key="i"
        >
          {{ c }}
        </li>
      </ul>
      <p>請按「放棄修改」重新載入後再改。</p>
    </el-alert>

    <el-alert
      v-if="saveConflict && saveConflict.duplicates.length"
      type="warning"
      show-icon
      title="以下公差段和現有資料重複，這次整批沒有儲存任何資料："
      class="save-alert"
    >
      <ul>
        <li
          v-for="(d, i) in saveConflict.duplicates"
          :key="i"
        >
          {{ d }}
        </li>
      </ul>
    </el-alert>

    <el-alert
      v-if="hasSplitMarks"
      type="info"
      show-icon
      :closable="false"
      title="已切開的分段還沒有儲存"
      class="save-alert"
    >
      <p>
        綠底是新切出的段（公差值先沿用被切的那一段，請確認後再存），黃底是被切的段（上界已縮小）。
        按「儲存變更」才會寫入；「放棄修改」可以全部還原。
      </p>
    </el-alert>

    <div
      ref="tableCardRef"
      class="surface-card table-card"
    >
      <el-table
        :data="rows"
        :row-class-name="rowClassName"
        size="small"
        border
        max-height="640"
        style="width: 100%"
      >
        <el-table-column
          label="代碼"
          width="100"
        >
          <template #default="{ row }">
            <el-input
              v-model="row.code"
              size="small"
            />
          </template>
        </el-table-column>
        <el-table-column
          label="形狀"
          width="96"
        >
          <template #default="{ row }">
            <el-input
              v-model="row.shape"
              size="small"
            />
          </template>
        </el-table-column>
        <el-table-column
          label="參數"
          width="96"
        >
          <template #default="{ row }">
            <el-input
              v-model="row.shape_param"
              size="small"
            />
          </template>
        </el-table-column>
        <el-table-column
          label="尺寸下界"
          width="90"
        >
          <template #default="{ row }">
            <el-input-number
              v-model="row.size_gt"
              :controls="false"
              size="small"
              style="width: 100%"
            />
          </template>
        </el-table-column>
        <el-table-column
          label="尺寸上界"
          width="90"
        >
          <template #default="{ row }">
            <el-input-number
              v-model="row.size_le"
              :controls="false"
              size="small"
              style="width: 100%"
            />
          </template>
        </el-table-column>
        <el-table-column
          v-for="state in processStates"
          :key="state"
          :label="state"
        >
          <el-table-column
            :label="`(-)`"
            width="80"
          >
            <template #default="{ row }">
              <el-input-number
                v-model="row.cells[state].tol_minus"
                :controls="false"
                :precision="3"
                size="small"
                style="width: 100%"
              />
            </template>
          </el-table-column>
          <el-table-column
            :label="`(+)`"
            width="80"
          >
            <template #default="{ row }">
              <el-input-number
                v-model="row.cells[state].tol_plus"
                :controls="false"
                :precision="3"
                size="small"
                style="width: 100%"
              />
            </template>
          </el-table-column>
        </el-table-column>
        <el-table-column
          label="最後修改者"
          width="100"
        >
          <template #default="{ row }">
            {{ row.updated_by }}
          </template>
        </el-table-column>
        <el-table-column
          label="最後修改時間"
          width="170"
        >
          <template #default="{ row }">
            <span class="nowrap">{{ row.updated_at ? formatDateTime(row.updated_at) : "" }}</span>
          </template>
        </el-table-column>
        <el-table-column
          label=""
          width="70"
          fixed="right"
        >
          <template #default="{ row }">
            <el-button
              v-if="row.isNew"
              link
              type="danger"
              size="small"
              @click="removeNewRow(row)"
            >
              移除
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog
      v-model="splitDialogOpen"
      title="插入分段點"
      width="520px"
    >
      <p class="split-help">
        輸入一個尺寸數值，系統會找到包含它的那一段，並在這個數值把它切成兩段，其他段都不動。
        尺寸範圍是「下界 &lt; 尺寸 ≤ 上界」，所以這個數值本身算在下面那一段。
      </p>
      <el-form
        label-width="80px"
        @submit.prevent
      >
        <el-form-item label="形狀">
          <el-select
            v-model="splitForm.shape"
            style="width: 100%"
          >
            <el-option
              v-for="s in shapeOptions"
              :key="s"
              :label="s"
              :value="s"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="參數">
          <el-select
            v-model="splitForm.shape_param"
            style="width: 100%"
          >
            <el-option
              v-for="p in paramOptions"
              :key="p"
              :label="p"
              :value="p"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="分段點">
          <el-input-number
            v-model="splitForm.at"
            :controls="false"
            :precision="2"
            :min="0"
            :max="99999.99"
            style="width: 100%"
            @keydown.enter.prevent="confirmSplit"
          />
        </el-form-item>
        <el-form-item
          label="新段代碼"
          :error="splitCodeError ?? ''"
        >
          <el-input
            v-model="splitForm.code"
            maxlength="16"
            @input="splitCodeEdited = true"
            @keydown.enter.prevent="confirmSplit"
          />
        </el-form-item>
      </el-form>

      <el-alert
        v-if="splitProblem"
        type="warning"
        show-icon
        :closable="false"
        :title="splitProblem"
      />
      <div
        v-else-if="splitPreview"
        class="split-preview"
      >
        <div>
          <span class="split-tag">原本</span>
          {{ splitPreview.code }}：{{ splitPreview.original }}
        </div>
        <div>
          <span class="split-tag split-tag-cut">切成</span>
          {{ splitPreview.code }}：{{ splitPreview.lower }}
        </div>
        <div>
          <span class="split-tag split-tag-new">新段</span>
          {{ splitForm.code.trim() || "（未填代碼）" }}：{{ splitPreview.upper }}
          <span class="split-note">公差值先沿用 {{ splitPreview.code }}</span>
        </div>
      </div>
      <p
        v-else
        class="split-help"
      >
        輸入分段點後，這裡會顯示切開的結果。
      </p>

      <template #footer>
        <el-button @click="splitDialogOpen = false">
          取消
        </el-button>
        <el-button
          type="primary"
          :disabled="!canConfirmSplit"
          @click="confirmSplit"
        >
          插入
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.save-alert {
  margin-bottom: 12px;
}
.save-alert ul {
  margin: 4px 0;
  padding-left: 20px;
}
.save-alert p {
  margin: 4px 0;
}
.table-card {
  padding: 16px;
}
/* The number inputs live in narrow columns. Element Plus pads each side of the
   input by 11px, which left only ~33px for the digits (a value such as 12.345
   was cut off); 4px a side keeps even 999.999 fully visible. */
.table-card :deep(.el-input-number .el-input__wrapper) {
  padding-left: 4px;
  padding-right: 4px;
}
/* Pending (unsaved) split: green = the new segment, yellow = the one that was
   cut. el-table renders the <tr>s itself, hence :deep. */
.table-card :deep(.el-table .row-split-new > td.el-table__cell) {
  background: var(--el-color-success-light-9);
}
.table-card :deep(.el-table .row-split-cut > td.el-table__cell) {
  background: var(--el-color-warning-light-9);
}
.split-help {
  margin: 0 0 16px;
  color: #8a94a6;
  font-size: 13px;
  line-height: 1.6;
}
.split-preview {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 12px 14px;
  border-radius: var(--el-border-radius-base);
  background: #f7f8fb;
  font-size: 14px;
}
.split-tag {
  display: inline-block;
  min-width: 40px;
  margin-right: 6px;
  padding: 0 6px;
  border-radius: 4px;
  background: #e6e9f0;
  color: #5a6478;
  font-size: 12px;
  text-align: center;
}
.split-tag-cut {
  background: var(--el-color-warning-light-8);
  color: var(--el-color-warning-dark-2);
}
.split-tag-new {
  background: var(--el-color-success-light-8);
  color: var(--el-color-success-dark-2);
}
.split-note {
  margin-left: 8px;
  color: #8a94a6;
  font-size: 12px;
}
</style>
