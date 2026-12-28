<script setup lang="ts">
import type { GridRowData, ResolvedTable } from "../types";
import { rowValues, shown, tableGaps } from "../utils/defaultLookup";
import ValueList from "./ValueList.vue";

// What one table has to say on 預設值查詢. A single row is easier to read as
// labels and values; there are up to twenty of them.
defineProps<{ table: ResolvedTable }>();

const pageOf = (table: ResolvedTable, row?: GridRowData) => ({
  name: "param-console.grid-detail",
  params: { code: table.grid_code },
  query: row ? { focus: String(row._record_key) } : {},
});
</script>

<template>
  <section class="surface-card answer">
    <header class="answer-header">
      <h3>{{ table.title }}</h3>
      <span v-if="table.rows.length > 1">{{ table.rows.length }} 筆</span>
      <router-link
        class="link-more"
        :to="pageOf(table, table.rows.length === 1 ? table.rows[0] : undefined)"
      >
        {{ table.rows.length === 1 ? "看這一筆" : "開啟頁面" }}
      </router-link>
    </header>
    <ValueList
      v-if="table.rows.length === 1"
      :items="rowValues(table, table.rows[0])"
    />
    <div
      v-if="table.rows.length > 1"
      class="answer-scroll"
    >
      <table class="answer-table">
        <thead>
          <tr>
            <th
              v-for="f in table.fields"
              :key="f.column_name"
            >
              {{ f.label }}
            </th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in table.rows"
            :key="String(row._record_key)"
          >
            <td
              v-for="f in table.fields"
              :key="f.column_name"
            >
              {{ shown(row[f.column_name]) }}
            </td>
            <td>
              <router-link
                class="link-more nowrap"
                :to="pageOf(table, row)"
              >
                看這一筆
              </router-link>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <p
      v-for="gap in tableGaps(table)"
      :key="gap"
      class="answer-none"
    >
      {{ gap }}
    </p>
  </section>
</template>
