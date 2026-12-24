<script setup lang="ts">
import type { ApiProblem } from "@/utils/apiError";

// Shown in place of a page's data when it could not be read.
defineProps<{ problem: ApiProblem | null }>();
defineEmits<{ retry: [] }>();
</script>

<template>
  <el-alert
    v-if="problem"
    type="error"
    show-icon
    :closable="false"
    :title="`讀取失敗：${problem.title}`"
    class="load-problem"
  >
    <el-button
      size="small"
      @click="$emit('retry')"
    >
      重試
    </el-button>
  </el-alert>
</template>

<style scoped>
.load-problem {
  margin-bottom: 16px;
}
</style>
