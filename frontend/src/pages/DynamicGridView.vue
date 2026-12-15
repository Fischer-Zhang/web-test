<script setup lang="ts">
import type { AxiosError } from "axios";
import { ElMessage } from "element-plus";
import { computed, ref, watch } from "vue";
import { useRoute } from "vue-router";

import { apiClient } from "@/api/client";
import type {
  GridErrorDetail,
  GridFieldSchema,
  GridRowData,
  GridSaveResult,
  GridSchemaResponse,
} from "@/types/api";

// One component, driven entirely by console_grids/console_fields: this same
// file renders all 7 generic grid pages (退火客製、金相局部表面、盤線型體、
// 直棒型體、包裝方式、性質項目維護、R角大小). Adding an eighth later is a
// config change, not a new component -- see db/business-rules.md.

interface GridRow extends Record<string, unknown> {
  _isNew: boolean;
  // Values exactly as loaded from the server; null for a brand-new,
  // not-yet-saved row. Diffed against on save to decide what actually
  // changed (mirrors Excel's hidden 快照 sheet).
  _snapshot: GridRowData | null;
}

const route = useRoute();
const schema = ref<GridSchemaResponse | null>(null);
const rows = ref<GridRow[]>([]);
const loading = ref(true);
const saving = ref(false);
const saveErrors = ref<string[]>([]);
const saveConflict = ref<{ conflicts: string[]; duplicates: string[] } | null>(null);

const gridCode = computed(() => String(route.params.code ?? ""));

function cellText(v: unknown): string {
  return v === null || v === undefined ? "" : String(v).trim();
}

function blankRow(fields: GridFieldSchema[]): GridRow {
  const row: GridRow = { _isNew: true, _snapshot: null };
  for (const f of fields) {
    row[f.column_name] = f.data_type === "A" ? "啟用" : "";
  }
  return row;
}

async function load(): Promise<void> {
  loading.value = true;
  saveErrors.value = [];
  saveConflict.value = null;
  try {
    const [schemaResp, rowsResp] = await Promise.all([
      apiClient.get<GridSchemaResponse>(`/grids/${gridCode.value}/schema`),
      apiClient.get<{ rows: GridRowData[] }>(`/grids/${gridCode.value}`),
    ]);
    schema.value = schemaResp.data;
    rows.value = rowsResp.data.rows.map((r) => ({ ...r, _isNew: false, _snapshot: { ...r } }) as GridRow);
  } finally {
    loading.value = false;
  }
}

watch(gridCode, load, { immediate: true });

function fieldLabel(field: GridFieldSchema): string {
  return field.is_required ? `${field.label} *` : field.label;
}

// el-table's #default="{ row }" slot type doesn't propagate the GridRow
// generic through the globally auto-imported <el-table> tag (it comes
// through as Element Plus's own loose DefaultRow instead), so these take
// the same Record<string, unknown> shape GridRow extends rather than GridRow
// itself -- avoids a cast in every template call site for a distinction
// (the _isNew/_snapshot meta fields) that's only ever read via bracket
// access below anyway.
function isEditable(field: GridFieldSchema, row: Record<string, unknown>): boolean {
  if (field.edit_mode === "N") return false;
  if (field.edit_mode === "NEW") return row._isNew === true;
  return true;
}

function displayValue(field: GridFieldSchema, row: Record<string, unknown>): string {
  const v = row[field.column_name];
  if (v === null || v === undefined || v === "") return "";
  if (field.column_name.endsWith("_at")) {
    const d = new Date(String(v));
    if (!Number.isNaN(d.getTime())) return d.toLocaleString("zh-TW");
  }
  return String(v);
}

function addRow(): void {
  if (!schema.value) return;
  rows.value.push(blankRow(schema.value.fields));
}

function removeNewRow(row: Record<string, unknown>): void {
  rows.value = rows.value.filter((r) => r !== row);
}

function buildSaveRows(): { is_new: boolean; values: GridRowData; snapshot?: GridRowData }[] {
  if (!schema.value) return [];
  const insertFields = schema.value.fields.filter((f) => f.edit_mode === "Y" || f.edit_mode === "NEW");
  const updateFields = schema.value.fields.filter((f) => f.edit_mode === "Y");
  const keyFields = schema.value.fields.filter((f) => f.is_key);

  const out: { is_new: boolean; values: GridRowData; snapshot?: GridRowData }[] = [];
  for (const row of rows.value) {
    if (row._isNew) {
      const hasValue = insertFields.some(
        (f) => f.data_type !== "A" && cellText(row[f.column_name]) !== "",
      );
      if (!hasValue) continue;
      const values: GridRowData = {};
      for (const f of insertFields) values[f.column_name] = row[f.column_name] as string | number | null;
      out.push({ is_new: true, values });
    } else if (row._snapshot) {
      const changed = updateFields.some(
        (f) => cellText(row[f.column_name]) !== cellText(row._snapshot?.[f.column_name]),
      );
      if (!changed) continue;
      const values: GridRowData = {};
      for (const f of updateFields) values[f.column_name] = row[f.column_name] as string | number | null;
      const snapshot: GridRowData = {};
      for (const f of [...keyFields, ...updateFields]) {
        snapshot[f.column_name] = row._snapshot[f.column_name];
      }
      out.push({ is_new: false, values, snapshot });
    }
  }
  return out;
}

async function onSave(): Promise<void> {
  const payloadRows = buildSaveRows();
  saveErrors.value = [];
  saveConflict.value = null;
  if (payloadRows.length === 0) {
    ElMessage.info("沒有任何變更。");
    return;
  }
  saving.value = true;
  try {
    const resp = await apiClient.post<GridSaveResult>(`/grids/${gridCode.value}`, { rows: payloadRows });
    ElMessage.success(`已儲存：新增 ${resp.data.inserted} 筆、修改 ${resp.data.updated} 筆。`);
    await load();
  } catch (err) {
    const axiosErr = err as AxiosError<{ detail?: GridErrorDetail }>;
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
</script>

<template>
  <div v-loading="loading">
    <template v-if="schema">
      <div class="toolbar">
        <div>
          <h2>{{ schema.title }}</h2>
          <p
            v-if="schema.subtitle"
            class="hint"
          >
            {{ schema.subtitle }}
          </p>
          <p
            v-else
            class="hint"
          >
            黃色欄位可直接修改，* 為必填。新增列先填資料，按「儲存變更」才會真的寫入資料庫。
          </p>
        </div>
        <div class="toolbar-actions">
          <el-button @click="addRow">
            新增一列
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
        title="以下資料在你編輯期間已被其他人修改（或已刪除），這次沒有儲存任何資料："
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
        title="以下資料和現有資料重複，這次沒有儲存任何資料："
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

      <el-table
        :data="rows"
        size="small"
        border
        max-height="640"
        style="width: 100%"
      >
        <el-table-column
          v-for="field in schema.fields"
          :key="field.column_name"
          :label="fieldLabel(field)"
          min-width="130"
        >
          <template #default="{ row }">
            <template v-if="!isEditable(field, row)">
              <span class="ro-cell">{{ displayValue(field, row) }}</span>
            </template>
            <el-select
              v-else-if="field.data_type === 'A'"
              v-model="row[field.column_name]"
              size="small"
            >
              <el-option
                label="啟用"
                value="啟用"
              />
              <el-option
                label="停用"
                value="停用"
              />
            </el-select>
            <el-select
              v-else-if="field.list_values"
              v-model="row[field.column_name]"
              size="small"
              clearable
            >
              <el-option
                v-for="v in field.list_values"
                :key="v"
                :label="v"
                :value="v"
              />
            </el-select>
            <el-input
              v-else
              v-model="row[field.column_name]"
              size="small"
            />
          </template>
        </el-table-column>
        <el-table-column
          label=""
          width="70"
          fixed="right"
        >
          <template #default="{ row }">
            <el-button
              v-if="row._isNew"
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
    </template>
  </div>
</template>

<style scoped>
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 12px;
  gap: 16px;
}
.toolbar h2 {
  margin: 0 0 4px;
}
.hint {
  color: #909399;
  font-size: 13px;
  margin: 0;
}
.toolbar-actions {
  display: flex;
  gap: 8px;
  flex-shrink: 0;
  padding-top: 4px;
}
.save-alert {
  margin-bottom: 12px;
}
.save-alert ul {
  margin: 4px 0;
  padding-left: 20px;
}
.ro-cell {
  color: #606266;
}
</style>
