<script setup lang="ts">
import { ElMessage } from "element-plus";
import { computed, reactive, ref, useTemplateRef } from "vue";

import { apiClient } from "@/api/client";
import SaveProblem from "@/components/SaveProblem.vue";
import { useAuthStore } from "@/stores/auth";
import type { ChangePasswordRequest, CurrentUser } from "@/types/api";
import { type ApiProblem, describeError } from "@/utils/apiError";
import { MIN_PASSWORD_LENGTH, type PasswordForm, passwordProblems } from "@/utils/password";

const open = defineModel<boolean>("open", { required: true });

const auth = useAuthStore();

const form = reactive<PasswordForm>({ current: "", next: "", repeated: "" });
/** Nothing is called wrong before the first try. */
const tried = ref(false);
const sending = ref(false);
const refused = ref<ApiProblem | null>(null);
const firstBox = useTemplateRef("firstBox");

const problems = computed(() => passwordProblems(form));
const shown = computed<PasswordForm>(() => (tried.value ? problems.value : { current: "", next: "", repeated: "" }));

function reset(): void {
  Object.assign(form, { current: "", next: "", repeated: "" });
  tried.value = false;
  refused.value = null;
}

async function onSubmit(): Promise<void> {
  tried.value = true;
  refused.value = null;
  if (sending.value || Object.values(problems.value).some((text) => text !== "")) return;
  sending.value = true;
  try {
    const body: ChangePasswordRequest = { current_password: form.current, new_password: form.next };
    const { data } = await apiClient.post<CurrentUser>("/auth/change-password", body);
    auth.setUser(data);
    open.value = false;
    ElMessage.success("密碼已更改。其他裝置要用新密碼重新登入。");
  } catch (err) {
    refused.value = describeError(err);
  } finally {
    sending.value = false;
  }
}
</script>

<template>
  <!-- In <body>: the header it is opened from keeps to its own layer, and
       would leave the dialog behind the page. -->
  <el-dialog
    v-model="open"
    title="改密碼"
    width="400px"
    append-to-body
    @opened="firstBox?.focus()"
    @closed="reset"
  >
    <SaveProblem :problem="refused" />
    <el-form
      label-position="top"
      @submit.prevent="onSubmit"
    >
      <!-- Tells the browser's password manager whose password this is. -->
      <input
        type="text"
        autocomplete="username"
        :value="auth.user?.username"
        hidden
        readonly
      >
      <el-form-item
        label="目前的密碼"
        :error="shown.current"
      >
        <el-input
          ref="firstBox"
          v-model="form.current"
          type="password"
          show-password
          autocomplete="current-password"
        />
      </el-form-item>
      <el-form-item
        :label="`新密碼（至少 ${MIN_PASSWORD_LENGTH} 個字）`"
        :error="shown.next"
      >
        <el-input
          v-model="form.next"
          type="password"
          show-password
          autocomplete="new-password"
        />
      </el-form-item>
      <el-form-item
        label="再輸入一次新密碼"
        :error="shown.repeated"
      >
        <el-input
          v-model="form.repeated"
          type="password"
          show-password
          autocomplete="new-password"
        />
      </el-form-item>
      <!-- Enter in any of the boxes submits; the visible button is outside. -->
      <button
        type="submit"
        hidden
      />
    </el-form>
    <template #footer>
      <el-button @click="open = false">
        取消
      </el-button>
      <el-button
        type="primary"
        :loading="sending"
        @click="onSubmit"
      >
        改密碼
      </el-button>
    </template>
  </el-dialog>
</template>
