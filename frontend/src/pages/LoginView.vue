<script setup lang="ts">
import { ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { useAuthStore } from "@/stores/auth";

const router = useRouter();
const route = useRoute();
const auth = useAuthStore();

const username = ref("");
const password = ref("");
const submitting = ref(false);
const errorMessage = ref("");

async function onSubmit(): Promise<void> {
  if (!username.value || !password.value) return;
  submitting.value = true;
  errorMessage.value = "";
  try {
    await auth.login(username.value, password.value);
    const redirect = typeof route.query.redirect === "string" ? route.query.redirect : "/";
    await router.replace(redirect);
  } catch {
    errorMessage.value = "帳號或密碼錯誤";
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <div class="login-page">
    <div class="login-card">
      <div class="login-brand">
        <span class="login-mark">預</span>
        <div>
          <h1 class="login-title">
            預設值參數主控台
          </h1>
          <p class="login-subtitle">
            鋼種、公差、退火條件等製程參數管理
          </p>
        </div>
      </div>
      <el-form
        label-position="top"
        @submit.prevent="onSubmit"
      >
        <el-form-item label="帳號">
          <el-input
            v-model="username"
            autocomplete="username"
            @keyup.enter="onSubmit"
          />
        </el-form-item>
        <el-form-item label="密碼">
          <el-input
            v-model="password"
            type="password"
            show-password
            autocomplete="current-password"
            @keyup.enter="onSubmit"
          />
        </el-form-item>
        <el-alert
          v-if="errorMessage"
          :title="errorMessage"
          type="error"
          show-icon
          :closable="false"
          class="login-error"
        />
        <el-button
          type="primary"
          class="login-submit"
          :loading="submitting"
          @click="onSubmit"
        >
          登入
        </el-button>
      </el-form>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background:
    radial-gradient(circle at 20% 20%, rgba(46, 90, 172, 0.08), transparent 40%),
    radial-gradient(circle at 80% 80%, rgba(46, 90, 172, 0.06), transparent 40%),
    var(--app-bg);
}
.login-card {
  width: 380px;
  background: #fff;
  border-radius: var(--app-card-radius);
  box-shadow:
    0 2px 4px rgba(16, 24, 40, 0.04),
    0 12px 32px rgba(16, 24, 40, 0.08);
  padding: 32px 32px 28px;
}
.login-brand {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 28px;
}
.login-mark {
  width: 42px;
  height: 42px;
  flex-shrink: 0;
  border-radius: 10px;
  background: var(--el-color-primary);
  color: #fff;
  font-size: 18px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
}
.login-title {
  margin: 0;
  font-size: 17px;
  font-weight: 600;
  color: #1a2433;
}
.login-subtitle {
  margin: 4px 0 0;
  font-size: 12.5px;
  color: #8a94a6;
}
.login-error {
  margin-bottom: 16px;
}
.login-submit {
  width: 100%;
}
</style>
