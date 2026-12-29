<script setup lang="ts">
import { onMounted, ref } from "vue";

import LoadProblem from "@/components/LoadProblem.vue";
import { useLoad } from "@/composables/useLoad";
import { formatDateTime } from "@/utils/format";

import { api } from "../api";
import type { AnnealReportResponse, CustomAnnealRow } from "../types";
import { HARDNESS_KINDS, type HardnessKind, hardnessRange } from "../utils/hardness";

// Part of the report, not of the database: the wording is that of the Excel
// report, unit of the nitrogen included (db/business-rules.md section 6).
const COMPANY_RULES = [
  { name: "升溫曲線", text: "全部升溫至 550℃ 恆溫 1 小時，再升溫至保溫溫度。" },
  {
    name: "氮氣規範",
    text: "550℃ 開始用 25~30 MM³/Hr，填滿整爐後改用 5~7 MM³/Hr，持續到關爐。",
  },
  {
    name: "木精規範",
    text: "保溫溫度 ≥ 620℃ 時須使用木精。升溫時溫度至 550℃ 開始加入，降溫時溫度低於 620℃ 結束加入（單位 cc/分）。",
  },
  { name: "各爐木精量", text: "A爐 30、B爐 30、C爐 12、D爐 28（cc/分）" },
];

const report = ref<AnnealReportResponse | null>(null);
// The table shows one of the two, on paper as well.
const kind = ref<HardnessKind>("heat_treat");
const kinds = Object.entries(HARDNESS_KINDS).map(([value, label]) => ({ value, label }));
// On paper nobody can tell any more how old the values are.
const readAt = ref("");

const { loading, problem, load } = useLoad(
  async () => (await api.get<AnnealReportResponse>("/anneal-report")).data,
  (data) => {
    report.value = data;
    readAt.value = formatDateTime(new Date());
  },
);
onMounted(load);

const shown = (value: string | number | null): string | number => (value === null || value === "" ? "—" : value);

const sizeOf = (row: CustomAnnealRow): string =>
  row.size_min_mm === null ? String(row.size_max_mm) : `${row.size_min_mm}~${row.size_max_mm}`;

function onPrint(): void {
  window.print();
}
</script>

<template>
  <div v-loading="loading">
    <LoadProblem
      :problem="problem"
      @retry="load"
    />
    <div
      v-if="report && !problem"
      class="report"
    >
      <div class="page-header">
        <div>
          <h2>退火規範</h2>
          <p class="page-hint">
            使用中鋼種的標準條件 {{ report.standard.length }} 筆，啟用中的客製條件
            {{ report.custom.length }} 筆。資料時間：{{ readAt }}
          </p>
        </div>
        <div class="page-actions">
          <el-button
            type="primary"
            @click="onPrint"
          >
            列印（A4 橫向）
          </el-button>
        </div>
      </div>

      <div class="surface-card section">
        <h3>一、公司退火規範</h3>
        <dl class="rules">
          <template
            v-for="rule in COMPANY_RULES"
            :key="rule.name"
          >
            <dt>{{ rule.name }}</dt>
            <dd>{{ rule.text }}</dd>
          </template>
        </dl>
      </div>

      <div
        class="surface-card section standard"
        :class="{ 'is-forming': kind === 'forming' }"
      >
        <div class="section-head">
          <h3>二、標準退火條件（使用中鋼種）</h3>
          <el-segmented
            v-if="report.standard.length > 0"
            v-model="kind"
            class="kinds"
            :options="kinds"
            aria-label="顯示哪一種硬度"
          />
        </div>
        <p v-if="report.standard.length === 0">
          沒有使用中鋼種的標準退火條件。
        </p>
        <!-- Plain tables: these are for paper, where the head has to be
             repeated on every page and nothing may be cut off. -->
        <table v-else>
          <thead>
            <tr>
              <th rowspan="2">
                序
              </th>
              <th rowspan="2">
                國籍規格
              </th>
              <th rowspan="2">
                類別
              </th>
              <th rowspan="2">
                鋼種
              </th>
              <th rowspan="2">
                碳 %
              </th>
              <th rowspan="2">
                退火型式
              </th>
              <th colspan="2">
                保溫
              </th>
              <th colspan="2">
                升溫
              </th>
              <th colspan="3">
                爐冷
              </th>
              <th
                colspan="2"
                class="of-kind"
              >
                {{ HARDNESS_KINDS[kind] }}硬度
              </th>
            </tr>
            <tr>
              <th>溫度<br>℃</th>
              <th>時數<br>h</th>
              <th>速率<br>℃/h</th>
              <th>時數<br>h</th>
              <th>速率<br>℃/h</th>
              <th>降至<br>℃</th>
              <th>時數<br>h</th>
              <th class="of-kind range">
                範圍<template v-if="kind === 'heat_treat'">
                  <br><span class="center">(中心值)</span>
                </template>
              </th>
              <th class="of-kind unit">
                單位
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(row, i) in report.standard"
              :key="row.grade_name"
            >
              <td>{{ i + 1 }}</td>
              <td>{{ row.standard }}</td>
              <td>{{ row.category }}</td>
              <td class="name">
                {{ row.grade_name }}
              </td>
              <td>{{ shown(row.carbon) }}</td>
              <td>{{ shown(row.anneal_type) }}</td>
              <td>{{ row.hold_temp }}</td>
              <td>{{ shown(row.hold_hours) }}</td>
              <td>{{ row.heat_rate }}</td>
              <td>{{ shown(row.heat_hours) }}</td>
              <td>{{ row.cool_rate }}</td>
              <td>{{ row.cool_to_temp }}</td>
              <td>{{ shown(row.cool_hours) }}</td>
              <td class="of-kind range">
                {{ shown(hardnessRange(row, kind)) }}
                <span
                  v-if="kind === 'heat_treat' && row.heat_treat_hardness_center !== null"
                  class="center"
                >({{ row.heat_treat_hardness_center }})</span>
              </td>
              <td class="of-kind">
                {{ shown(row[`${kind}_hardness_unit`]) }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="surface-card section">
        <h3>三、客製退火條件（啟用中）</h3>
        <p v-if="report.custom.length === 0">
          沒有啟用中的客製退火條件。
        </p>
        <table v-else>
          <thead>
            <tr>
              <th rowspan="2">
                序
              </th>
              <th rowspan="2">
                客戶-產品
              </th>
              <th rowspan="2">
                型號／類別
              </th>
              <th rowspan="2">
                材質
              </th>
              <th rowspan="2">
                尺寸 mm
              </th>
              <th rowspan="2">
                退次
              </th>
              <th colspan="2">
                保溫
              </th>
              <th colspan="3">
                目標硬度 HRB
              </th>
            </tr>
            <tr>
              <th>溫度 ℃</th>
              <th>時數 h</th>
              <th>下限</th>
              <th>上限</th>
              <th>中心值</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(row, i) in report.custom"
              :key="i"
            >
              <td>{{ i + 1 }}</td>
              <td class="name">
                {{ row.customer_product }}
              </td>
              <td>{{ shown(row.model_category) }}</td>
              <td>{{ row.steel_grade }}</td>
              <td>{{ sizeOf(row) }}</td>
              <td>{{ row.anneal_pass_no }} 退</td>
              <td>{{ row.soak_temp }}</td>
              <td>{{ row.soak_hours }}</td>
              <td>{{ row.hardness_min }}</td>
              <td>{{ row.hardness_max }}</td>
              <td>{{ shown(row.hardness_target) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<style scoped>
.section {
  margin-bottom: 16px;
  overflow-x: auto;
}
h3 {
  margin: 0 0 14px;
  font-size: 15px;
  font-weight: 600;
  color: #1a2433;
}
.section-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
  margin-bottom: 12px;
}
.section-head h3 {
  margin: 0;
}
/* Which hardness the table shows: its columns have the colour of the button,
   down to the last row, where button and head are out of sight. */
.standard {
  --kind-color: #b4530a;
  --kind-head: #fdebd8;
  --kind-cell: #fffaf5;
}
.standard.is-forming {
  --kind-color: var(--el-color-primary);
  --kind-head: #d9e5f8;
  --kind-cell: #f6f9fe;
}
.kinds {
  --el-segmented-bg-color: #eef2f8;
  --el-segmented-item-selected-bg-color: var(--kind-color);
}
.kinds :deep(.el-segmented__item) {
  padding: 0 16px;
}
.rules {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 6px 16px;
  margin: 0;
  font-size: 14px;
  line-height: 1.6;
}
.rules dt {
  font-weight: 600;
}
.rules dd {
  margin: 0;
}
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
th,
td {
  /* Narrow at the sides: otherwise 碳 % wraps on a laptop's screen, and nearly
     every row takes two lines. */
  padding: 5px 4px;
  border: 1px solid #c3ccd3;
  text-align: center;
}
th {
  background: #eef2f8;
  color: #33415c;
  font-weight: 600;
  line-height: 1.3;
}
.name {
  font-weight: 600;
}
td.of-kind {
  background: var(--kind-cell);
  white-space: nowrap;
}
th.of-kind {
  background: var(--kind-head);
  color: var(--kind-color);
}
/* The same for both kinds, so that nothing moves when switching. */
.range {
  width: 8em;
}
.unit {
  width: 3.5em;
}
.center {
  color: #5a6478;
  font-weight: 400;
}
tbody tr:hover td {
  background: #f5f8fe;
}

@media print {
  .report {
    page: anneal-report;
  }
  .section {
    margin: 0 0 6mm;
    padding: 0;
    border-radius: 0;
    overflow: visible;
  }
  .kinds {
    display: none;
  }
  h3,
  .section-head {
    margin-bottom: 2mm;
    break-after: avoid;
  }
  h3 {
    font-size: 11pt;
  }
  .rules {
    font-size: 9pt;
    line-height: 1.4;
  }
  table {
    font-size: 8pt;
  }
  th,
  td {
    padding: 0.8mm 0.6mm;
  }
  th {
    /* Browsers leave backgrounds out unless told not to. */
    print-color-adjust: exact;
  }
  tr {
    break-inside: avoid;
  }
}
</style>

<!-- Not scoped: a page size belongs to no element. It has a name so that it
     only applies to this report, whichever pages were open before. -->
<style>
@page anneal-report {
  size: A4 landscape;
  margin: 10mm;
}
</style>
