<script setup lang="ts">
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, h, onMounted, ref, useTemplateRef } from "vue";
import { useRoute, useRouter } from "vue-router";

import LoadProblem from "@/components/LoadProblem.vue";
import SaveProblem from "@/components/SaveProblem.vue";
import { useLoad } from "@/composables/useLoad";
import { useUnsavedGuard } from "@/composables/useUnsavedGuard";
import { useAuthStore } from "@/stores/auth";
import { type ApiProblem, describeError } from "@/utils/apiError";

import { api } from "../api";
import EditCell from "../components/EditCell.vue";
import HistoryLink from "../components/HistoryLink.vue";
import NumberInput from "../components/NumberInput.vue";
import SuggestInput from "../components/SuggestInput.vue";
import { useReveal } from "../composables/useReveal";
import type { AnnealingPayload, SteelGradeDetail, SteelGradeSaveResult } from "../types";
import { cellProblem, type CellProblems } from "../utils/cellProblems";
import {
  type BasicColumn,
  blankForm,
  type CompositionRow,
  compositionText,
  describeGradeChanges,
  describeGradeDeletions,
  fieldText,
  formOf,
  type GradeForm,
  gradeProblems,
  isFieldChanged,
  newComposition,
  planGradeSave,
} from "../utils/steelForm";

// The rules (what is a change, what is sent, which box a complaint belongs
// to) are in utils/steelForm.ts. AppLayout.vue mounts the page anew for every
// grade, so nothing here has to be reset when going from one to the next.

type AnnealingNumber = Exclude<
  keyof AnnealingPayload,
  "anneal_type" | "heat_treat_hardness_unit" | "forming_hardness_unit"
>;

const ANNEALING_FIELDS: { column: AnnealingNumber; label: string; required?: boolean }[] = [
  { column: "hold_temp", label: "保溫溫度 ℃", required: true },
  { column: "hold_hours", label: "保溫時數 hr" },
  { column: "ac1_temp", label: "AC1 溫度 ℃" },
  { column: "heat_rate", label: "升溫速率 ℃/hr", required: true },
  { column: "cool_rate", label: "爐冷速率 ℃/hr", required: true },
  { column: "cool_to_temp", label: "爐冷至溫度 ℃", required: true },
];
// Each gets a row of the form to itself: 下限, 上限 and the unit they are in.
const HARDNESSES = [
  {
    label: "熱處理硬度",
    low: "heat_treat_hardness_min",
    high: "heat_treat_hardness_max",
    unit: "heat_treat_hardness_unit",
  },
  { label: "成型加工硬度", low: "forming_hardness_min", high: "forming_hardness_max", unit: "forming_hardness_unit" },
] as const;

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();

const gradeId = route.params.id ? Number(route.params.id) : null;
const isNew = gradeId === null;

const lookups = ref({
  standards: [] as string[],
  categories: [] as string[],
  annealTypes: [] as string[],
  elements: [] as string[],
  statuses: [] as string[],
  hardnessUnits: [] as string[],
});
const detail = ref<SteelGradeDetail | null>(null);
/** What is in the database, in the same shape as `form`; null for a new grade. */
const loaded = ref<GradeForm | null>(null);
const form = ref<GradeForm>(blankForm());
const ready = ref(false);
const saving = ref(false);
const saveProblem = ref<ApiProblem | null>(null);
const fieldProblems = ref<CellProblems>(new Map());
/** Set once a new grade is stored, on the way to its own page. */
const created = ref(false);

const { loading, problem, load } = useLoad(
  async () => {
    const lookup = async (name: string): Promise<string[]> => (await api.get<string[]>(`/lookups/${name}`)).data;
    const [standards, categories, annealTypes, elements, statuses, hardnessUnits, grade] = await Promise.all([
      lookup("standards"),
      lookup("categories"),
      lookup("anneal-types"),
      lookup("elements"),
      lookup("statuses"),
      lookup("hardness-units"),
      isNew ? null : api.get<SteelGradeDetail>(`/steel-grades/${gradeId}`),
    ]);
    return {
      lookups: { standards, categories, annealTypes, elements, statuses, hardnessUnits },
      grade: grade?.data ?? null,
    };
  },
  (data) => {
    lookups.value = data.lookups;
    detail.value = data.grade;
    const fresh = data.grade ? formOf(data.grade) : null;
    loaded.value = fresh;
    form.value = fresh ? structuredClone(fresh) : blankForm();
    saveProblem.value = null;
    fieldProblems.value = new Map();
    ready.value = true;
  },
);

const reveal = useReveal(useTemplateRef("sections"));

onMounted(async () => {
  if ((await load()) && route.query.section) void reveal(`.section-${String(route.query.section)}`, { focus: false });
});

const changes = computed(() => (created.value ? "" : describeGradeChanges(form.value, loaded.value)));
const { confirmDiscard } = useUnsavedGuard(() => changes.value);

/** Everything EditCell needs to know about one box. */
function cell(path: string): {
  editable: boolean;
  text: string;
  changed: boolean;
  before: string;
  problem: string;
} {
  const text = fieldText(form.value, path);
  return {
    editable: auth.canEdit,
    text,
    changed: isFieldChanged(form.value, loaded.value, path),
    before: loaded.value ? fieldText(loaded.value, path) : "",
    problem: cellProblem(fieldProblems.value, 0, path, text),
  };
}
const problemOf = (path: string): string => cell(path).problem;

// el-table hands rows to its slots as loosely typed records.
const asRow = (row: unknown): CompositionRow => row as CompositionRow;

/** Excel may have stored an element this page's list doesn't know. */
function elementOptions(row: CompositionRow): string[] {
  const own = row.loaded?.element;
  return own && !lookups.value.elements.includes(own) ? [own, ...lookups.value.elements] : lookups.value.elements;
}

function addComposition(): void {
  const row = newComposition();
  form.value.compositions.push(row);
  void reveal(`.row-${row.uid}`);
}

function removeComposition(row: CompositionRow): void {
  form.value.compositions = form.value.compositions.filter((c) => c.uid !== row.uid);
}

async function confirmDeletions(): Promise<boolean> {
  const lines = describeGradeDeletions(form.value, loaded.value);
  if (lines.length === 0) return true;
  try {
    await ElMessageBox.confirm(
      h(
        "ul",
        { style: "margin: 0; padding-left: 18px" },
        lines.map((line) => h("li", line)),
      ),
      "這次儲存會刪除",
      { type: "warning", confirmButtonText: "刪除並儲存", cancelButtonText: "取消", autofocus: false },
    );
    return true;
  } catch {
    return false;
  }
}

async function onSave(): Promise<void> {
  const { payload, compositionUids } = planGradeSave(form.value, detail.value?.version ?? null);
  if (!(await confirmDeletions())) return;
  saving.value = true;
  saveProblem.value = null;
  try {
    if (isNew) {
      const { data } = await api.post<SteelGradeSaveResult>("/steel-grades", payload);
      created.value = true;
      await router.replace({ name: "param-console.steel-grade-edit", params: { id: data.id } });
    } else {
      await api.put<SteelGradeSaveResult>(`/steel-grades/${gradeId}`, payload);
      await load();
    }
    ElMessage.success("已儲存。");
  } catch (err) {
    saveProblem.value = describeError(err);
    fieldProblems.value = gradeProblems(saveProblem.value.issues, form.value, compositionUids);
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
    <template v-if="ready && !problem">
      <div class="page-header">
        <div>
          <h2>{{ isNew ? "新增鋼種" : `鋼種 ${loaded?.basic.name}` }}</h2>
          <p class="page-hint">
            <template v-if="detail">
              最後修改：{{ detail.updated_by }}，
              <HistoryLink
                table="steel_grades"
                :record-key="detail.name"
                :at="detail.updated_at"
              />
            </template>
            <template v-else>
              * 為必填；化學成分至少要填一個元素。
            </template>
          </p>
        </div>
        <div class="page-actions">
          <el-button @click="router.push({ name: 'param-console.steel-grades' })">
            返回清單
          </el-button>
          <template v-if="auth.canEdit">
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
              {{ changes && !isNew ? `儲存（${changes}）` : "儲存" }}
            </el-button>
          </template>
        </div>
      </div>

      <SaveProblem
        :problem="saveProblem"
        @reload="load"
      />

      <div ref="sections">
        <div class="surface-card section">
          <h3 class="section-title">
            基本資料
          </h3>
          <el-form
            label-width="130px"
            require-asterisk-position="right"
            class="form-grid"
            @submit.prevent
          >
            <el-form-item
              v-for="f in [
                { column: 'name', label: '鋼種名稱', required: true },
                { column: 'code', label: '代碼' },
                { column: 'short_name', label: '簡稱' },
                { column: 'standard', label: '國籍規格', required: true, suggest: lookups.standards },
                { column: 'category', label: '類別', required: true, suggest: lookups.categories },
                { column: 'subcategory', label: '子類別' },
                { column: 'status', label: '使用狀態', required: true, choose: lookups.statuses },
                { column: 'other_elements', label: '其他元素' },
                { column: 'characteristics', label: '特性' },
                { column: 'remarks', label: '備註', multiline: true },
              ] as {
                column: BasicColumn;
                label: string;
                required?: boolean;
                suggest?: string[];
                choose?: string[];
                multiline?: boolean;
              }[]"
              :key="f.column"
              :label="f.label"
              :required="f.required && auth.canEdit"
              :error="problemOf(f.column)"
              :class="{ 'whole-row': f.multiline }"
            >
              <EditCell v-bind="cell(f.column)">
                <SuggestInput
                  v-if="f.suggest"
                  v-model="form.basic[f.column]"
                  :options="f.suggest"
                />
                <el-select
                  v-else-if="f.choose"
                  v-model="form.basic[f.column]"
                >
                  <el-option
                    v-for="o in f.choose"
                    :key="o"
                    :label="o"
                    :value="o"
                  />
                </el-select>
                <el-input
                  v-else
                  v-model="form.basic[f.column]"
                  :type="f.multiline ? 'textarea' : 'text'"
                  :rows="2"
                />
              </EditCell>
            </el-form-item>
          </el-form>
        </div>

        <div class="surface-card section section-compositions">
          <h3 class="section-title">
            化學成分
          </h3>
          <el-table
            :data="form.compositions"
            row-key="uid"
            :row-class-name="({ row }: { row: unknown }) => `row-${asRow(row).uid}`"
            size="small"
            border
            empty-text="還沒有任何元素"
            class="compositions"
          >
            <el-table-column
              :label="auth.canEdit ? '元素 *' : '元素'"
              width="130"
            >
              <template #default="{ row }">
                <EditCell v-bind="cell(`compositions.${asRow(row).uid}.element`)">
                  <el-select
                    v-model="asRow(row).element"
                    size="small"
                    filterable
                    placeholder=""
                    aria-label="元素"
                  >
                    <el-option
                      v-for="e in elementOptions(asRow(row))"
                      :key="e"
                      :label="e"
                      :value="e"
                    />
                  </el-select>
                </EditCell>
              </template>
            </el-table-column>
            <el-table-column
              v-for="side in [
                { column: 'min_pct', label: '含量下限 %' },
                { column: 'max_pct', label: '含量上限 %' },
              ] as const"
              :key="side.column"
              :label="side.label"
              width="130"
            >
              <template #default="{ row }">
                <EditCell v-bind="cell(`compositions.${asRow(row).uid}.${side.column}`)">
                  <NumberInput
                    v-model="asRow(row)[side.column]"
                    size="small"
                    :label="side.label"
                  />
                </EditCell>
              </template>
            </el-table-column>
            <el-table-column
              label="顯示文字"
              min-width="160"
            >
              <template #default="{ row }">
                {{ compositionText(asRow(row)) }}
              </template>
            </el-table-column>
            <el-table-column
              v-if="auth.canEdit"
              label=""
              width="64"
            >
              <template #default="{ row }">
                <el-button
                  link
                  type="danger"
                  size="small"
                  @click="removeComposition(asRow(row))"
                >
                  移除
                </el-button>
              </template>
            </el-table-column>
          </el-table>
          <el-button
            v-if="auth.canEdit"
            class="add-row"
            @click="addComposition"
          >
            新增元素
          </el-button>
        </div>

        <div class="surface-card section section-annealing">
          <h3 class="section-title">
            標準退火條件
          </h3>
          <el-checkbox
            v-if="auth.canEdit"
            v-model="form.hasAnnealing"
            class="anneal-toggle"
          >
            這個鋼種有標準退火條件
          </el-checkbox>
          <p
            v-else-if="!form.hasAnnealing"
            class="page-hint"
          >
            沒有設定。
          </p>
          <template v-if="form.hasAnnealing">
            <el-form
              label-width="130px"
              require-asterisk-position="right"
              class="form-grid"
              @submit.prevent
            >
              <el-form-item
                label="退火型式"
                :error="problemOf('annealing.anneal_type')"
              >
                <EditCell v-bind="cell('annealing.anneal_type')">
                  <SuggestInput
                    v-model="form.annealing.anneal_type"
                    :options="lookups.annealTypes"
                  />
                </EditCell>
              </el-form-item>
              <el-form-item
                v-for="f in ANNEALING_FIELDS"
                :key="f.column"
                :label="f.label"
                :required="f.required && auth.canEdit"
                :error="problemOf(`annealing.${f.column}`)"
              >
                <EditCell v-bind="cell(`annealing.${f.column}`)">
                  <NumberInput v-model="form.annealing[f.column]" />
                </EditCell>
              </el-form-item>
              <template
                v-for="hardness in HARDNESSES"
                :key="hardness.unit"
              >
                <el-form-item
                  :label="`${hardness.label}下限`"
                  :error="problemOf(`annealing.${hardness.low}`)"
                  class="starts-row"
                >
                  <EditCell v-bind="cell(`annealing.${hardness.low}`)">
                    <NumberInput v-model="form.annealing[hardness.low]" />
                  </EditCell>
                </el-form-item>
                <el-form-item
                  :label="`${hardness.label}上限`"
                  :error="problemOf(`annealing.${hardness.high}`)"
                >
                  <EditCell v-bind="cell(`annealing.${hardness.high}`)">
                    <NumberInput v-model="form.annealing[hardness.high]" />
                  </EditCell>
                </el-form-item>
                <el-form-item
                  :label="`${hardness.label}單位`"
                  :error="problemOf(`annealing.${hardness.unit}`)"
                >
                  <EditCell v-bind="cell(`annealing.${hardness.unit}`)">
                    <el-select
                      v-model="form.annealing[hardness.unit]"
                      clearable
                    >
                      <el-option
                        v-for="u in lookups.hardnessUnits"
                        :key="u"
                        :label="u"
                        :value="u"
                      />
                    </el-select>
                  </EditCell>
                </el-form-item>
              </template>
            </el-form>
            <p
              v-if="detail?.annealing"
              class="page-hint"
            >
              自動計算：升溫時數 {{ detail.annealing.heat_hours ?? "—" }} h、
              爐冷時數 {{ detail.annealing.cool_hours ?? "—" }} h、
              熱處理硬度中心值 {{ detail.annealing.heat_treat_hardness_center ?? "—" }}{{ auth.canEdit ? "（儲存後更新）" : "" }}
            </p>
          </template>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.section {
  margin-bottom: 16px;
  /* When scrolled to: below the menu, which stays in place. */
  scroll-margin: 72px 0 16px;
}
.section-title {
  margin: 0 0 16px;
  font-size: 15px;
  font-weight: 600;
  color: #1a2433;
}
.form-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  column-gap: 16px;
  max-width: 1080px;
}
.whole-row {
  grid-column: 1 / -1;
}
.starts-row {
  grid-column-start: 1;
}
@media (max-width: 1000px) {
  .form-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}
.compositions {
  max-width: 640px;
}
.add-row {
  margin-top: 12px;
}
.anneal-toggle {
  margin-bottom: 12px;
}
</style>
