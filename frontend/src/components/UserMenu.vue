<script setup lang="ts">
import { computed, ref } from "vue";
import { useRouter } from "vue-router";

import PasswordDialog from "@/components/PasswordDialog.vue";
import { useAuthStore } from "@/stores/auth";

const auth = useAuthStore();
const router = useRouter();
const passwordOpen = ref(false);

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
        disable-transitions
        :type="roleTagType"
      >
        {{ roleLabel }}
      </el-tag>
    </span>
    <div class="user-actions">
      <el-button
        size="small"
        text
        @click="passwordOpen = true"
      >
        改密碼
      </el-button>
      <el-button
        size="small"
        text
        @click="onLogout"
      >
        登出
      </el-button>
    </div>
    <PasswordDialog v-model:open="passwordOpen" />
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
.user-actions :deep(.el-button.is-text) {
  margin: 0;
  color: var(--app-header-text-dim);
}
/* Not enough header width for the name too: keep avatar + role (the full
   name is in the chip's tooltip). */
@media (max-width: 1200px) {
  .user-name {
    display: none;
  }
}
.user-actions :deep(.el-button.is-text:hover) {
  color: #fff;
  background: rgba(255, 255, 255, 0.08);
}
</style>
