<script setup lang="ts">
import type { AxiosError } from "axios";
import { ElMessage } from "element-plus";
import { computed, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { apiClient } from "@/api/client";
import type {
  AnnealingDetail,
  AnnealingPayload,
  CompositionPayload,
  SteelGradeDetail,
  SteelGradeErrorDetail,
  SteelGradeSaveRequest,
  SteelGradeSaveResult,
} from "@/types/api";

interface CompositionRow {
  element: string;
  min_pct: number | null;
  max_pct: number | null;
  raw_text: string | null;
  // A row loaded from the server keeps its exact raw_text until the user
  // actually edits min/max -- only then is it re-derived (db/business-
  // rules.md §8: "沒改過的元素保留原始文字寫法"). A brand-new row has
  // nothing original to preserve, so it starts touched.
  touched: boolean;
}

const route = useRoute();
const router = useRouter();

const gradeId = computed(() => (route.params.id ? Number(route.params.id) : null));
const isNew = computed(() => gradeId.value === null);

const loading = ref(false);
const saving = ref(false);
const saveErrors = ref<string[]>([]);
const conflictMessage = ref("");

const standards = ref<string[]>([]);
const categories = ref<string[]>([]);
const annealTypes = ref<string[]>([]);
const elements = ref<string[]>([]);
const statuses = ref<string[]>([]);

const form = reactive({
  code: "" as string,
  standard: "" as string,
  category: "" as string,
  subcategory: "" as string,
  name: "" as string,
  short_name: "" as string,
  other_elements: "" as string,
  characteristics: "" as string,
  remarks: "" as string,
  status: "使用中" as string,
});
const version = ref<number | null>(null);
const compositions = ref<CompositionRow[]>([]);
const hasAnnealing = ref(false);
const annealing = reactive<AnnealingPayload>({
  ac1_temp: null,
  anneal_type: null,
  hold_temp: 0,
  hold_hours: null,
  heat_rate: 0,
  cool_rate: 0,
  cool_to_temp: 0,
  hrb_min: null,
  hrb_max: null,
});
// Read-only STORED GENERATED values, shown once loaded from the server --
// never sent back, and not recomputed locally (the formulas in
// db/schema_reference.sql are only a best-effort guess, see its header).
const computedAnnealing = ref<Pick<AnnealingDetail, "heat_hours" | "cool_hours" | "hrb_center"> | null>(null);

function blankCompositionRow(): CompositionRow {
  return { element: "", min_pct: null, max_pct: null, raw_text: "", touched: true };
}

function formatRawText(minPct: number | null, maxPct: number | null): string {
  if (minPct !== null && maxPct !== null) return `${minPct}-${maxPct}`;
  if (maxPct !== null) return `≤${maxPct}`;
  if (minPct !== null) return `≥${minPct}`;
  return "";
}

// Loosely typed to Record<string, unknown>, not CompositionRow: el-table's
// #default="{ row }" slot resolves to Element Plus's own loose DefaultRow
// type rather than the generic, the same mismatch DynamicGridView.vue
// documents for the same reason.
function onBoundsChanged(row: Record<string, unknown>): void {
  row.touched = true;
  row.raw_text = formatRawText(row.min_pct as number | null, row.max_pct as number | null);
}

function addCompositionRow(): void {
  compositions.value.push(blankCompositionRow());
}

function removeCompositionRow(row: Record<string, unknown>): void {
  compositions.value = compositions.value.filter((r) => r !== row);
}

function compositionDisplayText(row: Record<string, unknown>): string {
  if (row.touched) return formatRawText(row.min_pct as number | null, row.max_pct as number | null);
  return (row.raw_text as string | null) ?? "";
}

function resetForNew(): void {
  Object.assign(form, {
    code: "",
    standard: "",
    category: "",
    subcategory: "",
    name: "",
    short_name: "",
    other_elements: "",
    characteristics: "",
    remarks: "",
    status: "使用中",
  });
  version.value = null;
  compositions.value = [blankCompositionRow()];
  hasAnnealing.value = false;
  computedAnnealing.value = null;
}

async function loadLookups(): Promise<void> {
  const [s, c, a, e, st] = await Promise.all([
    apiClient.get<string[]>("/lookups/standards"),
    apiClient.get<string[]>("/lookups/categories"),
    apiClient.get<string[]>("/lookups/anneal-types"),
    apiClient.get<string[]>("/lookups/elements"),
    apiClient.get<string[]>("/lookups/statuses"),
  ]);
  standards.value = s.data;
  categories.value = c.data;
  annealTypes.value = a.data;
  elements.value = e.data;
  statuses.value = st.data;
}

async function loadGrade(): Promise<void> {
  if (gradeId.value === null) {
    resetForNew();
    return;
  }
  loading.value = true;
  try {
    const resp = await apiClient.get<SteelGradeDetail>(`/steel-grades/${gradeId.value}`);
    const detail = resp.data;
    Object.assign(form, {
      code: detail.code ?? "",
      standard: detail.standard,
      category: detail.category,
      subcategory: detail.subcategory ?? "",
      name: detail.name,
      short_name: detail.short_name ?? "",
      other_elements: detail.other_elements ?? "",
      characteristics: detail.characteristics ?? "",
      remarks: detail.remarks ?? "",
      status: detail.status,
    });
    version.value = detail.version;
    compositions.value = detail.compositions.map((c) => ({ ...c, touched: false }));
    if (detail.annealing) {
      hasAnnealing.value = true;
      const { heat_hours, cool_hours, hrb_center, ...rest } = detail.annealing;
      Object.assign(annealing, rest);
      computedAnnealing.value = { heat_hours, cool_hours, hrb_center };
    } else {
      hasAnnealing.value = false;
      computedAnnealing.value = null;
    }
  } finally {
    loading.value = false;
  }
}

async function load(): Promise<void> {
  await Promise.all([loadLookups(), loadGrade()]);
}

watch(gradeId, load, { immediate: true });

function onToggleAnnealing(value: string | number | boolean): void {
  if (!value) computedAnnealing.value = null;
}

function buildCompositionsPayload(): CompositionPayload[] {
  return compositions.value
    .filter((r) => r.element !== "" || r.min_pct !== null || r.max_pct !== null)
    .map((r) => ({
      element: r.element,
      min_pct: r.min_pct,
      max_pct: r.max_pct,
      raw_text: r.touched ? formatRawText(r.min_pct, r.max_pct) : r.raw_text,
    }));
}

async function onSubmit(): Promise<void> {
  saveErrors.value = [];
  conflictMessage.value = "";

  const payload: SteelGradeSaveRequest = {
    code: form.code || null,
    standard: form.standard,
    category: form.category,
    subcategory: form.subcategory || null,
    name: form.name,
    short_name: form.short_name || null,
    other_elements: form.other_elements || null,
    characteristics: form.characteristics || null,
    remarks: form.remarks || null,
    status: form.status,
    version: version.value,
    compositions: buildCompositionsPayload(),
    annealing: hasAnnealing.value ? { ...annealing } : null,
  };

  saving.value = true;
  try {
    const resp = isNew.value
      ? await apiClient.post<SteelGradeSaveResult>("/steel-grades", payload)
      : await apiClient.put<SteelGradeSaveResult>(`/steel-grades/${gradeId.value}`, payload);
    ElMessage.success("已儲存。");
    if (isNew.value) {
      await router.replace({ name: "steel-grade-edit", params: { id: resp.data.id } });
    } else {
      version.value = resp.data.version;
      await loadGrade();
    }
  } catch (err) {
    const axiosErr = err as AxiosError<{ detail?: SteelGradeErrorDetail }>;
    const detail = axiosErr.response?.data?.detail;
    if (axiosErr.response?.status === 422 && detail?.errors) {
      saveErrors.value = detail.errors;
    } else if (axiosErr.response?.status === 409 && detail?.message) {
      conflictMessage.value = detail.message;
    } else {
      ElMessage.error("儲存失敗，請稍後再試。");
    }
  } finally {
    saving.value = false;
  }
}

async function onReload(): Promise<void> {
  conflictMessage.value = "";
  await loadGrade();
}

function onCancel(): void {
  void router.push({ name: "steel-grades" });
}
</script>

<template>
  <div v-loading="loading">
    <div class="page-header">
      <div>
        <h2>{{ isNew ? "新增鋼種" : `編輯鋼種：${form.name}` }}</h2>
        <p class="page-hint">
          含化學成分、標準退火條件；儲存時整組一起比對版本，避免跟別人同時修改互相覆蓋。
        </p>
      </div>
      <div class="page-actions">
        <el-button @click="onCancel">
          返回清單
        </el-button>
        <el-button
          type="primary"
          :loading="saving"
          @click="onSubmit"
        >
          儲存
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
      v-if="conflictMessage"
      type="warning"
      show-icon
      :title="conflictMessage"
      class="save-alert"
    >
      <el-button
        size="small"
        @click="onReload"
      >
        重新載入最新資料
      </el-button>
    </el-alert>

    <div class="surface-card section">
      <h3 class="section-title">
        基本資料
      </h3>
      <el-form
        label-width="110px"
        class="basic-form"
      >
        <div class="form-grid">
          <el-form-item label="鋼種名稱 *">
            <el-input v-model="form.name" />
          </el-form-item>
          <el-form-item label="代碼">
            <el-input v-model="form.code" />
          </el-form-item>
          <el-form-item label="簡稱">
            <el-input v-model="form.short_name" />
          </el-form-item>
          <el-form-item label="國籍規格 *">
            <el-select
              v-model="form.standard"
              filterable
              allow-create
              default-first-option
              style="width: 100%"
            >
              <el-option
                v-for="s in standards"
                :key="s"
                :label="s"
                :value="s"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="類別 *">
            <el-select
              v-model="form.category"
              filterable
              allow-create
              default-first-option
              style="width: 100%"
            >
              <el-option
                v-for="c in categories"
                :key="c"
                :label="c"
                :value="c"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="子類別">
            <el-input v-model="form.subcategory" />
          </el-form-item>
          <el-form-item label="使用狀態 *">
            <el-select
              v-model="form.status"
              style="width: 100%"
            >
              <el-option
                v-for="s in statuses"
                :key="s"
                :label="s"
                :value="s"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="其他元素">
            <el-input v-model="form.other_elements" />
          </el-form-item>
          <el-form-item label="特性">
            <el-input v-model="form.characteristics" />
          </el-form-item>
        </div>
        <el-form-item label="備註">
          <el-input
            v-model="form.remarks"
            type="textarea"
            :rows="2"
          />
        </el-form-item>
      </el-form>
    </div>

    <div class="surface-card section">
      <h3 class="section-title">
        化學成分
      </h3>
      <el-table
        :data="compositions"
        size="small"
        border
      >
        <el-table-column
          label="元素"
          width="120"
        >
          <template #default="{ row }">
            <el-select
              v-model="row.element"
              size="small"
            >
              <el-option
                v-for="e in elements"
                :key="e"
                :label="e"
                :value="e"
              />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column
          label="含量下限 %"
          width="130"
        >
          <template #default="{ row }">
            <el-input-number
              v-model="row.min_pct"
              :controls="false"
              size="small"
              style="width: 100%"
              @change="onBoundsChanged(row)"
            />
          </template>
        </el-table-column>
        <el-table-column
          label="含量上限 %"
          width="130"
        >
          <template #default="{ row }">
            <el-input-number
              v-model="row.max_pct"
              :controls="false"
              size="small"
              style="width: 100%"
              @change="onBoundsChanged(row)"
            />
          </template>
        </el-table-column>
        <el-table-column label="顯示文字（存檔時會用到的文字）">
          <template #default="{ row }">
            {{ compositionDisplayText(row) }}
          </template>
        </el-table-column>
        <el-table-column
          label=""
          width="70"
        >
          <template #default="{ row }">
            <el-button
              link
              type="danger"
              size="small"
              @click="removeCompositionRow(row)"
            >
              移除
            </el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-button
        class="add-row-btn"
        @click="addCompositionRow"
      >
        新增元素
      </el-button>
    </div>

    <div class="surface-card section">
      <h3 class="section-title">
        標準退火條件
      </h3>
      <el-checkbox
        v-model="hasAnnealing"
        class="anneal-toggle"
        @change="onToggleAnnealing"
      >
        這個鋼種有設定標準退火條件
      </el-checkbox>

      <el-form
        v-if="hasAnnealing"
        label-width="140px"
        class="basic-form anneal-form"
      >
        <div class="form-grid">
          <el-form-item label="保溫溫度(℃) *">
            <el-input-number
              v-model="annealing.hold_temp"
              :controls="false"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item label="保溫時數(hr)">
            <el-input-number
              v-model="annealing.hold_hours"
              :controls="false"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item label="AC1溫度(℃)">
            <el-input-number
              v-model="annealing.ac1_temp"
              :controls="false"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item label="退火型式">
            <el-select
              v-model="annealing.anneal_type"
              filterable
              allow-create
              default-first-option
              clearable
              style="width: 100%"
            >
              <el-option
                v-for="t in annealTypes"
                :key="t"
                :label="t"
                :value="t"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="升溫速率(℃/hr) *">
            <el-input-number
              v-model="annealing.heat_rate"
              :controls="false"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item label="爐冷速率(℃/hr) *">
            <el-input-number
              v-model="annealing.cool_rate"
              :controls="false"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item label="爐冷至溫度(℃) *">
            <el-input-number
              v-model="annealing.cool_to_temp"
              :controls="false"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item label="HRB下限">
            <el-input-number
              v-model="annealing.hrb_min"
              :controls="false"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item label="HRB上限">
            <el-input-number
              v-model="annealing.hrb_max"
              :controls="false"
              style="width: 100%"
            />
          </el-form-item>
        </div>
        <p
          v-if="computedAnnealing"
          class="computed-hint"
        >
          資料庫自動算出：升溫時數 {{ computedAnnealing.heat_hours ?? "—" }} h、
          爐冷時數 {{ computedAnnealing.cool_hours ?? "—" }} h、
          HRB中心 {{ computedAnnealing.hrb_center ?? "—" }}
          （存檔後會依新的數值重新計算）
        </p>
      </el-form>
    </div>
  </div>
</template>

<style scoped>
.save-alert {
  margin-bottom: 16px;
}
.save-alert ul {
  margin: 4px 0;
  padding-left: 20px;
}
.section {
  margin-bottom: 16px;
}
.section-title {
  margin: 0 0 16px;
  font-size: 15px;
  font-weight: 600;
  color: #1a2433;
}
.basic-form {
  max-width: 900px;
}
.form-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  column-gap: 16px;
}
@media (max-width: 900px) {
  .form-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}
.add-row-btn {
  margin-top: 12px;
}
.anneal-toggle {
  margin-bottom: 16px;
}
.anneal-form {
  margin-top: 4px;
}
.computed-hint {
  color: #909399;
  font-size: 13px;
}
</style>
