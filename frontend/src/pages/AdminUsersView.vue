<script setup lang="ts">
import type { AxiosError } from "axios";
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, onMounted, reactive, ref } from "vue";

import { apiClient } from "@/api/client";
import { useAuthStore } from "@/stores/auth";
import type {
  AdminUserCreateRequest,
  AdminUserErrorDetail,
  AdminUserListItem,
  AdminUserUpdateRequest,
  AppUserRole,
} from "@/types/api";

const auth = useAuthStore();

const users = ref<AdminUserListItem[]>([]);
const loading = ref(true);

const createDialogOpen = ref(false);
const createForm = reactive<AdminUserCreateRequest>({
  username: "",
  password: "",
  display_name: "",
  role: "viewer",
});
const createErrors = ref<string[]>([]);
const creating = ref(false);

const editDialogOpen = ref(false);
const editTarget = ref<AdminUserListItem | null>(null);
const editForm = reactive<{ display_name: string; role: AppUserRole; is_active: boolean; password: string }>({
  display_name: "",
  role: "viewer",
  is_active: true,
  password: "",
});
const editErrors = ref<string[]>([]);
const saving = ref(false);

const isEditingSelf = computed(() => editTarget.value?.id === auth.user?.id);

function roleLabel(role: AppUserRole): string {
  return role === "admin" ? "管理員" : role === "editor" ? "編輯" : "檢視";
}

async function load(): Promise<void> {
  loading.value = true;
  try {
    const resp = await apiClient.get<AdminUserListItem[]>("/admin/users");
    users.value = resp.data;
  } finally {
    loading.value = false;
  }
}

function formatDateTime(value: string | null): string {
  return value ? new Date(value).toLocaleString("zh-TW") : "—";
}

function openCreateDialog(): void {
  createForm.username = "";
  createForm.password = "";
  createForm.display_name = "";
  createForm.role = "viewer";
  createErrors.value = [];
  createDialogOpen.value = true;
}

function extractErrors(err: unknown): string[] {
  const axiosErr = err as AxiosError<{ detail?: AdminUserErrorDetail | string }>;
  const detail = axiosErr.response?.data?.detail;
  if (typeof detail === "string") return [detail];
  if (detail && Array.isArray(detail.errors)) return detail.errors;
  return ["操作失敗，請稍後再試。"];
}

async function onCreateSubmit(): Promise<void> {
  createErrors.value = [];
  if (!createForm.username || !createForm.password || !createForm.display_name) {
    createErrors.value = ["‧帳號、密碼、顯示名稱都要填"];
    return;
  }
  creating.value = true;
  try {
    await apiClient.post("/admin/users", createForm);
    ElMessage.success("已建立帳號。");
    createDialogOpen.value = false;
    await load();
  } catch (err) {
    createErrors.value = extractErrors(err);
  } finally {
    creating.value = false;
  }
}

// Loosely typed to Record<string, unknown>, not AdminUserListItem: el-table's
// #default="{ row }" slot resolves to Element Plus's own loose DefaultRow
// type rather than the generic (same mismatch DynamicGridView.vue and
// SteelGradeEditView.vue document for the same reason).
function openEditDialog(row: Record<string, unknown>): void {
  const target = row as unknown as AdminUserListItem;
  editTarget.value = target;
  editForm.display_name = target.display_name;
  editForm.role = target.role;
  editForm.is_active = target.is_active;
  editForm.password = "";
  editErrors.value = [];
  editDialogOpen.value = true;
}

async function onEditSubmit(): Promise<void> {
  if (!editTarget.value) return;
  editErrors.value = [];
  const payload: AdminUserUpdateRequest = { display_name: editForm.display_name };
  if (!isEditingSelf.value) {
    payload.role = editForm.role;
    payload.is_active = editForm.is_active;
  }
  if (editForm.password) payload.password = editForm.password;

  saving.value = true;
  try {
    await apiClient.put(`/admin/users/${editTarget.value.id}`, payload);
    ElMessage.success("已更新。");
    editDialogOpen.value = false;
    await load();
  } catch (err) {
    editErrors.value = extractErrors(err);
  } finally {
    saving.value = false;
  }
}

async function onRevokeSessions(row: Record<string, unknown>): Promise<void> {
  const target = row as unknown as AdminUserListItem;
  try {
    await ElMessageBox.confirm(
      `確定要強制登出「${target.display_name}」目前所有的登入狀態嗎？`,
      "強制登出",
      { type: "warning" },
    );
  } catch {
    return;
  }
  try {
    await apiClient.post(`/admin/users/${target.id}/revoke-sessions`);
    ElMessage.success("已強制登出。");
  } catch {
    ElMessage.error("操作失敗，請稍後再試。");
  }
}

onMounted(load);
</script>

<template>
  <div v-loading="loading">
    <div class="page-header">
      <div>
        <h2>使用者管理</h2>
        <p class="page-hint">
          管理登入帳號；停用帳號會同時強制登出該帳號目前所有的登入狀態。
        </p>
      </div>
      <div class="page-actions">
        <el-button
          type="primary"
          @click="openCreateDialog"
        >
          新增使用者
        </el-button>
      </div>
    </div>

    <div class="surface-card">
      <el-table
        :data="users"
        size="small"
        empty-text="沒有任何帳號"
      >
        <el-table-column
          prop="username"
          label="帳號"
          width="160"
        />
        <el-table-column
          prop="display_name"
          label="顯示名稱"
          width="140"
        />
        <el-table-column
          label="角色"
          width="90"
        >
          <template #default="{ row }">
            <el-tag :type="row.role === 'admin' ? 'warning' : row.role === 'editor' ? 'primary' : 'info'">
              {{ roleLabel(row.role) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column
          label="狀態"
          width="90"
        >
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'info'">
              {{ row.is_active ? "使用中" : "已停用" }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column
          label="建立時間"
          width="160"
        >
          <template #default="{ row }">
            {{ formatDateTime(row.created_at) }}
          </template>
        </el-table-column>
        <el-table-column label="最後登入">
          <template #default="{ row }">
            {{ formatDateTime(row.last_login_at) }}
          </template>
        </el-table-column>
        <el-table-column
          label=""
          width="170"
          fixed="right"
        >
          <template #default="{ row }">
            <el-button
              link
              size="small"
              @click="openEditDialog(row)"
            >
              編輯
            </el-button>
            <el-button
              link
              type="danger"
              size="small"
              :disabled="row.id === auth.user?.id"
              @click="onRevokeSessions(row)"
            >
              強制登出
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog
      v-model="createDialogOpen"
      title="新增使用者"
      width="420px"
    >
      <el-alert
        v-if="createErrors.length"
        type="error"
        show-icon
        :closable="false"
        class="dialog-alert"
      >
        <ul>
          <li
            v-for="(e, i) in createErrors"
            :key="i"
          >
            {{ e }}
          </li>
        </ul>
      </el-alert>
      <el-form
        label-position="top"
        @submit.prevent="onCreateSubmit"
      >
        <el-form-item label="帳號">
          <el-input v-model="createForm.username" />
        </el-form-item>
        <el-form-item label="顯示名稱">
          <el-input v-model="createForm.display_name" />
        </el-form-item>
        <el-form-item label="密碼（至少 8 碼）">
          <el-input
            v-model="createForm.password"
            type="password"
            show-password
          />
        </el-form-item>
        <el-form-item label="角色">
          <el-select
            v-model="createForm.role"
            style="width: 100%"
          >
            <el-option
              label="檢視"
              value="viewer"
            />
            <el-option
              label="編輯"
              value="editor"
            />
            <el-option
              label="管理員"
              value="admin"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialogOpen = false">
          取消
        </el-button>
        <el-button
          type="primary"
          :loading="creating"
          @click="onCreateSubmit"
        >
          建立
        </el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="editDialogOpen"
      :title="`編輯使用者：${editTarget?.username ?? ''}`"
      width="420px"
    >
      <el-alert
        v-if="editErrors.length"
        type="error"
        show-icon
        :closable="false"
        class="dialog-alert"
      >
        <ul>
          <li
            v-for="(e, i) in editErrors"
            :key="i"
          >
            {{ e }}
          </li>
        </ul>
      </el-alert>
      <p
        v-if="isEditingSelf"
        class="page-hint"
      >
        不能修改自己的角色或啟用狀態，請另一位管理員操作。
      </p>
      <el-form
        label-position="top"
        @submit.prevent="onEditSubmit"
      >
        <el-form-item label="顯示名稱">
          <el-input v-model="editForm.display_name" />
        </el-form-item>
        <el-form-item label="角色">
          <el-select
            v-model="editForm.role"
            :disabled="isEditingSelf"
            style="width: 100%"
          >
            <el-option
              label="檢視"
              value="viewer"
            />
            <el-option
              label="編輯"
              value="editor"
            />
            <el-option
              label="管理員"
              value="admin"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="狀態">
          <el-switch
            v-model="editForm.is_active"
            :disabled="isEditingSelf"
            active-text="使用中"
            inactive-text="停用"
          />
        </el-form-item>
        <el-form-item label="重設密碼（留空＝不變更）">
          <el-input
            v-model="editForm.password"
            type="password"
            show-password
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editDialogOpen = false">
          取消
        </el-button>
        <el-button
          type="primary"
          :loading="saving"
          @click="onEditSubmit"
        >
          儲存
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.dialog-alert {
  margin-bottom: 16px;
}
.dialog-alert ul {
  margin: 4px 0;
  padding-left: 20px;
}
</style>
