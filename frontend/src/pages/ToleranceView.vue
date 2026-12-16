<script setup lang="ts">
import type { AxiosError } from "axios";
import { ElMessage } from "element-plus";
import { onMounted, ref } from "vue";

import { apiClient } from "@/api/client";
import type {
  ToleranceErrorDetail,
  ToleranceSaveResult,
  ToleranceSegmentListItem,
  ToleranceSegmentSavePayload,
  ToleranceValuePayload,
} from "@/types/api";

type CellPair = { tol_minus: number | null; tol_plus: number | null };

interface ToleranceRow {
  id: number | null;
  isNew: boolean;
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

function formatDateTime(value: string): string {
  return new Date(value).toLocaleString("zh-TW");
}

function addRow(): void {
  rows.value.push(blankRow());
}

function removeNewRow(row: Record<string, unknown>): void {
  rows.value = rows.value.filter((r) => r !== row);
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
        </p>
      </div>
      <div class="page-actions">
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

    <div class="surface-card table-card">
      <el-table
        :data="rows"
        size="small"
        border
        max-height="640"
        style="width: 100%"
      >
        <el-table-column
          label="代碼"
          width="110"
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
          width="110"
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
          width="110"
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
          width="100"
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
          width="100"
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
            width="90"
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
            width="90"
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
          width="110"
        >
          <template #default="{ row }">
            {{ row.updated_by }}
          </template>
        </el-table-column>
        <el-table-column
          label="最後修改時間"
          width="150"
        >
          <template #default="{ row }">
            {{ row.updated_at ? formatDateTime(row.updated_at) : "" }}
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
.table-card {
  padding: 16px;
}
</style>
