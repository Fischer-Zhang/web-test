<script setup lang="ts">
import { computed, onMounted, ref } from "vue";

import LoadProblem from "@/components/LoadProblem.vue";
import { useLoad } from "@/composables/useLoad";

import { api } from "../api";
import ResolvedTableCard from "../components/ResolvedTableCard.vue";
import SuggestInput from "../components/SuggestInput.vue";
import ValueList from "../components/ValueList.vue";
import { useAddressFilters } from "../composables/useAddressFilters";
import type { Resolution, ResolvedTolerance } from "../types";
import {
  annealingValues,
  canBeAsked,
  hasSize,
  nothingFound,
  plainText,
  questionParams,
  questionProblem,
  SIZE_NAMES,
  sizeBoxes,
  sizeHint,
} from "../utils/defaultLookup";
import { toleranceText } from "../utils/toleranceRows";

// 退火客製 is looked up by grade and customer, the other tables by size.
const CUSTOM_ANNEALING = "anneal_cus";

const { draft, applied, follow, apply } = useAddressFilters([
  "shape",
  ...SIZE_NAMES,
  "steel",
  "customer",
  "pass",
]);
const inputProblem = ref("");
const NO_SIZES = { shape: "", size: "", width: "", height: "", diagonal: "", steel: "", customer: "", pass: "" };

const lists = ref({ shapes: [] as string[], steels: [] as string[], customers: [] as string[], states: [] as string[] });
/** What is measured on each shape. */
const dimensions = ref<Record<string, string[]>>({});
const { problem: listsProblem, load: loadLists } = useLoad(
  async () => {
    const names = ["shapes", "steel-names", "customers", "process-states"];
    return Promise.all([
      api.get<Record<string, string[]>>("/resolve/dimensions"),
      ...names.map((name) => api.get<string[]>(`/lookups/${name}`)),
    ] as const);
  },
  ([measured, shapes, steels, customers, states]) => {
    dimensions.value = measured.data;
    lists.value = { shapes: shapes.data, steels: steels.data, customers: customers.data, states: states.data };
  },
);
// By what was asked, not by what is being typed: a box doesn't go away while
// it is emptied.
const boxes = computed(() =>
  sizeBoxes(dimensions.value, draft.shape, draft.shape === applied.value.shape ? applied.value : NO_SIZES),
);
onMounted(loadLists);

const answer = ref<Resolution | null>(null);
const { loading, problem, load } = useLoad(
  async () =>
    canBeAsked(applied.value)
      ? (await api.get<Resolution>("/resolve", { params: questionParams(applied.value) })).data
      : null,
  (data) => {
    answer.value = data;
  },
);
follow(() => {
  // Not only the form asks: this may be an address somebody typed.
  inputProblem.value = questionProblem(applied.value);
  return load();
});

const bySize = computed(() => answer.value?.tables.filter((t) => t.grid_code !== CUSTOM_ANNEALING) ?? []);
const custom = computed(() => answer.value?.tables.filter((t) => t.grid_code === CUSTOM_ANNEALING) ?? []);

function ask(): void {
  inputProblem.value = questionProblem(draft);
  if (inputProblem.value !== "") return;
  const sizes = Object.fromEntries(SIZE_NAMES.map((name) => [name, plainText(draft[name])]));
  apply({ ...sizes, pass: plainText(draft.pass) });
}

/** Sizes that aren't measured on the new shape go: they would no longer show. */
function onShape(): void {
  const kept = boxes.value.map((b) => b.name);
  for (const name of SIZE_NAMES) if (!kept.includes(name)) draft[name] = "";
  ask();
}

function clearAll(): void {
  apply(NO_SIZES);
}

function tolerancesOf({ segment }: ResolvedTolerance): string[] {
  return lists.value.states.map((state) => toleranceText(segment?.values.find((v) => v.process_state === state)));
}
</script>

<template>
  <div>
    <div class="page-header">
      <div>
        <h2>預設值查詢</h2>
        <p class="page-hint">
          輸入條件，看實際適用哪些預設值；改完資料也可以用這裡確認結果。只查啟用中的設定，空白的條件不限制。
        </p>
      </div>
    </div>

    <LoadProblem
      :problem="listsProblem"
      @retry="loadLists"
    />

    <form
      class="surface-card question"
      @submit.prevent="ask"
    >
      <label>
        <span>形狀</span>
        <el-select
          v-model="draft.shape"
          placeholder="全部形狀"
          clearable
          :value-on-clear="''"
          :empty-values="['']"
          @change="onShape"
        >
          <el-option
            v-for="s in lists.shapes"
            :key="s"
            :label="s"
            :value="s"
          />
        </el-select>
      </label>
      <label
        v-for="box in boxes"
        :key="box.name"
        :class="{ narrow: boxes.length > 1 }"
      >
        <span>{{ box.label }} mm</span>
        <el-input
          v-model="draft[box.name]"
          inputmode="decimal"
          autocomplete="off"
          :placeholder="boxes.length > 1 ? '' : '例如 12'"
        />
      </label>
      <label>
        <span>鋼種</span>
        <SuggestInput
          v-model="draft.steel"
          :options="lists.steels"
          @select="ask"
          @keydown.enter="ask"
        />
      </label>
      <label>
        <span>客戶-產品</span>
        <SuggestInput
          v-model="draft.customer"
          :options="lists.customers"
          @select="ask"
          @keydown.enter="ask"
        />
      </label>
      <label class="narrow">
        <span>退次</span>
        <el-input
          v-model="draft.pass"
          inputmode="numeric"
          autocomplete="off"
        />
      </label>
      <div class="question-actions">
        <el-button
          type="primary"
          native-type="submit"
        >
          查詢
        </el-button>
        <el-button
          text
          @click="clearAll"
        >
          清除
        </el-button>
      </div>
      <p
        v-if="inputProblem"
        class="question-problem"
        role="alert"
      >
        {{ inputProblem }}
      </p>
      <p
        v-if="sizeHint(boxes)"
        class="question-hint"
      >
        {{ sizeHint(boxes) }}
      </p>
    </form>

    <LoadProblem
      :problem="problem"
      @retry="load"
    />

    <p
      v-if="!answer && !loading && !problem"
      class="start-hint"
    >
      輸入尺寸，會列出公差、R角與直棒、盤線型體；輸入鋼種或客戶，會列出退火條件。
      長方形、異形請先選形狀，就能分別輸入寬、高。
    </p>
    <div
      v-if="answer && !problem"
      v-loading="loading"
      class="answers"
    >
      <section
        v-if="hasSize(applied)"
        class="surface-card answer whole-row"
      >
        <header class="answer-header">
          <h3>尺寸公差（mm）</h3>
          <router-link
            class="link-more"
            :to="{ name: 'param-console.tolerances' }"
          >
            開啟頁面
          </router-link>
        </header>
        <p
          v-if="answer.tolerances.length === 0"
          class="answer-none"
        >
          {{ applied.shape ? `「${applied.shape}」還沒有任何公差段` : "還沒有任何公差段" }}
        </p>
        <div
          v-else
          class="answer-scroll"
        >
          <table class="answer-table">
            <thead>
              <tr>
                <th>形狀</th>
                <th>參數</th>
                <th>查詢尺寸</th>
                <th>代碼</th>
                <th>尺寸範圍</th>
                <th
                  v-for="state in lists.states"
                  :key="state"
                >
                  {{ state }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="t in answer.tolerances"
                :key="`${t.shape}／${t.shape_param}`"
              >
                <td>{{ t.shape }}</td>
                <td>{{ t.shape_param }}</td>
                <td>{{ t.size }}</td>
                <template v-if="t.segment">
                  <td>
                    <router-link
                      class="link-more"
                      :to="{ name: 'param-console.tolerances', query: { focus: t.segment.code } }"
                    >
                      {{ t.segment.code }}
                    </router-link>
                  </td>
                  <td>{{ t.segment.size_gt }} &lt; 尺寸 ≤ {{ t.segment.size_le }}</td>
                  <td
                    v-for="(text, i) in tolerancesOf(t)"
                    :key="i"
                    class="value"
                  >
                    {{ text }}
                  </td>
                </template>
                <td
                  v-else
                  :colspan="2 + lists.states.length"
                  class="answer-none"
                >
                  {{ nothingFound({ covers: t.covers }) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <ResolvedTableCard
        v-for="t in bySize"
        :key="t.grid_code"
        :table="t"
        :class="{ 'whole-row': t.rows.length > 1 }"
      />

      <template v-if="applied.steel">
        <section
          v-if="answer.grades.length === 0"
          class="surface-card answer whole-row"
        >
          <header class="answer-header">
            <h3>標準退火條件</h3>
          </header>
          <p class="answer-none">
            鋼種清單裡沒有「{{ applied.steel }}」
          </p>
        </section>
        <section
          v-for="g in answer.grades"
          :key="g.id"
          class="surface-card answer whole-row"
        >
          <header class="answer-header">
            <h3>標準退火條件：{{ g.name }}</h3>
            <el-tag
              v-if="g.status === '停用'"
              type="info"
              size="small"
              disable-transitions
            >
              鋼種已停用
            </el-tag>
            <router-link
              class="link-more"
              :to="{ name: 'param-console.steel-grade-edit', params: { id: g.id }, query: { section: 'annealing' } }"
            >
              看這個鋼種
            </router-link>
          </header>
          <ValueList
            v-if="g.annealing"
            :items="annealingValues(g.annealing)"
          />
          <p
            v-else
            class="answer-none"
          >
            這個鋼種沒有設定標準退火條件
          </p>
        </section>
      </template>

      <ResolvedTableCard
        v-for="t in custom"
        :key="t.grid_code"
        :table="t"
        class="whole-row"
      />
    </div>
  </div>
</template>

<style scoped>
.question {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 12px 16px;
  margin-bottom: 16px;
}
.question label {
  display: flex;
  flex: 1 1 150px;
  flex-direction: column;
  gap: 4px;
  max-width: 240px;
}
.question label.narrow {
  flex: 0 1 80px;
}
.question label > span {
  color: #5a6478;
  font-size: 13px;
}
.question-actions {
  display: flex;
}
.question-problem {
  flex-basis: 100%;
  margin: 0;
  color: var(--el-color-danger);
  font-size: 13px;
}
.question-hint {
  flex-basis: 100%;
  margin: 0;
  color: #8a94a6;
  font-size: 13px;
}
.start-hint {
  margin: 48px 0;
  color: #8a94a6;
  text-align: center;
}
.answers {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}
.whole-row {
  grid-column: 1 / -1;
}
@media (max-width: 1000px) {
  .answers {
    grid-template-columns: minmax(0, 1fr);
  }
}
.value {
  font-weight: 600;
  white-space: nowrap;
}
</style>
