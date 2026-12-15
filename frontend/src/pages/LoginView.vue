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
    <el-card
      class="login-card"
      shadow="always"
    >
      <h1 class="login-title">
        預設值參數主控台
      </h1>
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
    </el-card>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f2f4f6;
}
.login-card {
  width: 360px;
}
.login-title {
  margin: 0 0 24px;
  font-size: 20px;
  text-align: center;
  color: #1f2d3d;
}
.login-error {
  margin-bottom: 16px;
}
.login-submit {
  width: 100%;
}
</style>
