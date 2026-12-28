<script setup lang="ts">
import { formatDateTime } from "@/utils/format";

import { useGridsStore } from "../stores/grids";
import type { ChangeLogRow } from "../types";
import { actionTag } from "../utils/changeActions";
import { recordLink, recordOf, tablePage } from "../utils/tablePages";

// Entries of the change log, for 修改紀錄 and for the latest ones on 主控台.
withDefaults(defineProps<{ rows: ChangeLogRow[]; emptyText: string; loading?: boolean; ofOneRecord?: boolean }>(), {
  loading: false,
  ofOneRecord: false,
});

const tables = useGridsStore();

// el-table hands rows to its slots untyped.
const asRow = (row: unknown): ChangeLogRow => row as ChangeLogRow;

/** Where the record is now; nowhere if this entry is about deleting it. */
function linkOf({ table_name, record_key, action_type }: ChangeLogRow): string | null {
  const isWhole = recordOf(table_name, record_key) === record_key;
  return action_type === "刪除" && isWhole ? null : recordLink(table_name, record_key, tables.grids);
}
</script>

<template>
  <el-table
    v-loading="loading"
    :data="rows"
    size="small"
    :empty-text="emptyText"
  >
    <el-table-column
      label="時間"
      width="160"
    >
      <template #default="{ row }">
        <span class="nowrap">{{ formatDateTime(asRow(row).changed_at) }}</span>
      </template>
    </el-table-column>
    <el-table-column
      prop="changed_by"
      label="修改者"
      width="130"
      show-overflow-tooltip
    />
    <el-table-column
      label="動作"
      width="76"
    >
      <template #default="{ row }">
        <el-tag
          size="small"
          disable-transitions
          :type="actionTag(asRow(row).action_type)"
        >
          {{ asRow(row).action_type }}
        </el-tag>
      </template>
    </el-table-column>
    <el-table-column
      label="類別"
      width="130"
    >
      <template #default="{ row }">
        {{ tablePage(asRow(row).table_name, tables.grids).label }}
      </template>
    </el-table-column>
    <el-table-column
      label="項目"
      min-width="190"
    >
      <template #default="{ row }">
        <router-link
          v-if="linkOf(asRow(row))"
          class="link-more record"
          :to="linkOf(asRow(row))!"
        >
          {{ asRow(row).record_key }}
        </router-link>
        <span
          v-else
          class="record"
        >{{ asRow(row).record_key }}</span>
      </template>
    </el-table-column>
    <el-table-column
      prop="change_note"
      label="變更內容"
      min-width="320"
    />
    <el-table-column
      v-if="!ofOneRecord"
      label=""
      width="80"
    >
      <template #default="{ row }">
        <router-link
          class="link-more"
          :to="{
            name: 'param-console.change-log',
            query: { table: asRow(row).table_name, key: recordOf(asRow(row).table_name, asRow(row).record_key) },
          }"
          title="只看這一筆資料的修改紀錄"
        >
          只看這筆
        </router-link>
      </template>
    </el-table-column>
  </el-table>
</template>

<style scoped>
/* Keys can be long, and have no spaces to break at. */
.record {
  overflow-wrap: anywhere;
}
</style>
