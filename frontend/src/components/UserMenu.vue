<script setup lang="ts">
import { computed } from "vue";
import { useRouter } from "vue-router";

import { useAuthStore } from "@/stores/auth";

const auth = useAuthStore();
const router = useRouter();

const roleLabel = computed(() => {
  switch (auth.user?.role) {
    case "admin":
      return "管理員";
    case "editor":
      return "編輯";
    case "viewer":
      return "檢視";
    default:
      return "";
  }
});

const roleTagType = computed<"warning" | "primary" | "info">(() => {
  switch (auth.user?.role) {
    case "admin":
      return "warning";
    case "editor":
      return "primary";
    default:
      return "info";
  }
});

const userInitial = computed(() => auth.user?.display_name?.trim().charAt(0) ?? "?");

async function onLogout(): Promise<void> {
  await auth.logout();
  await router.replace({ name: "login" });
}
</script>

<template>
  <div class="user-menu">
    <span
      class="user-chip"
      :title="auth.user?.display_name"
    >
      <span class="user-avatar">{{ userInitial }}</span>
      <span class="user-name">{{ auth.user?.display_name }}</span>
      <el-tag
        size="small"
        effect="dark"
        :type="roleTagType"
      >
        {{ roleLabel }}
      </el-tag>
    </span>
    <el-button
      size="small"
      text
      @click="onLogout"
    >
      登出
    </el-button>
  </div>
</template>

<style scoped>
.user-menu {
  display: flex;
  align-items: center;
  gap: 14px;
  white-space: nowrap;
}
.user-chip {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--app-header-text);
}
.user-avatar {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: var(--el-color-primary-light-3);
  color: #15233c;
  font-size: 12px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.user-menu :deep(.el-button.is-text) {
  color: var(--app-header-text-dim);
}
/* Not enough header width for the name too: keep avatar + role (the full
   name is in the chip's tooltip). */
@media (max-width: 1150px) {
  .user-name {
    display: none;
  }
}
.user-menu :deep(.el-button.is-text:hover) {
  color: #fff;
  background: rgba(255, 255, 255, 0.08);
}
</style>
