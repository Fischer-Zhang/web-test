<script setup lang="ts">
import { computed } from "vue";

import type { ApiProblem } from "@/utils/apiError";

// Shown above an editor when a save was refused. Whatever the reason, what
// was typed is still on the page; this says what to do about it.
const props = defineProps<{ problem: ApiProblem | null }>();
defineEmits<{ reload: [] }>();

const title = computed(() =>
  props.problem?.kind === "expired" ? "登入已過期，這次沒有儲存任何資料" : props.problem?.title,
);

function openLogin(): void {
  window.open("/login", "_blank", "noopener");
}
</script>

<template>
  <el-alert
    v-if="problem"
    :type="problem.kind === 'stale' || problem.kind === 'expired' ? 'warning' : 'error'"
    show-icon
    :closable="false"
    :title="title"
    class="save-problem"
  >
    <ul v-if="problem.lines.length">
      <li
        v-for="(line, i) in problem.lines"
        :key="i"
      >
        {{ line.replace(/^‧/, "") }}
      </li>
    </ul>
    <template v-if="problem.kind === 'expired'">
      <p>這一頁的修改都還在。請在新分頁登入，再回到這裡按一次儲存。</p>
      <el-button
        size="small"
        @click="openLogin"
      >
        開新分頁登入
      </el-button>
    </template>
    <template v-else-if="problem.kind === 'stale'">
      <p>重新載入會換成資料庫裡最新的內容，這一頁還沒存的修改會不見；需要的話請先記下來。</p>
      <el-button
        size="small"
        @click="$emit('reload')"
      >
        重新載入最新資料
      </el-button>
    </template>
  </el-alert>
</template>

<style scoped>
.save-problem {
  margin-bottom: 12px;
}
.save-problem ul {
  margin: 4px 0;
  padding-left: 18px;
}
.save-problem p {
  margin: 4px 0 8px;
}
</style>
