<script setup lang="ts">
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, onMounted, reactive, ref } from "vue";

import { apiClient } from "@/api/client";
import LoadProblem from "@/components/LoadProblem.vue";
import SaveProblem from "@/components/SaveProblem.vue";
import { useLoad } from "@/composables/useLoad";
import { useAuthStore } from "@/stores/auth";
import type { AdminUserCreateRequest, AdminUserListItem, AdminUserUpdateRequest, UserRole } from "@/types/api";
import { type ApiProblem, describeError, errorText } from "@/utils/apiError";
import { formatDateTime } from "@/utils/format";
import { MIN_PASSWORD_LENGTH } from "@/utils/password";

const auth = useAuthStore();

const users = ref<AdminUserListItem[]>([]);
const { loading, problem, load } = useLoad(
  async () => (await apiClient.get<AdminUserListItem[]>("/admin/users")).data,
  (data) => {
    users.value = data;
  },
);
onMounted(load);

const createDialogOpen = ref(false);
const createForm = reactive<AdminUserCreateRequest>({
  username: "",
  password: "",
  display_name: "",
  role: "viewer",
});
const createProblem = ref<ApiProblem | null>(null);
const creating = ref(false);

const editDialogOpen = ref(false);
const editTarget = ref<AdminUserListItem | null>(null);
const editForm = reactive<{ display_name: string; role: UserRole; is_active: boolean; password: string }>({
  display_name: "",
  role: "viewer",
  is_active: true,
  password: "",
});
const editProblem = ref<ApiProblem | null>(null);
const saving = ref(false);

const isEditingSelf = computed(() => editTarget.value?.id === auth.user?.id);

function roleLabel(role: UserRole): string {
  return role === "admin" ? "管理員" : role === "editor" ? "編輯" : "檢視";
}

/** What can be told without asking the server. */
function toCorrect(...lines: (string | false)[]): ApiProblem | null {
  const wrong = lines.filter((line) => line !== false);
  return wrong.length ? { kind: "invalid", title: "請修正以下問題", lines: wrong, issues: [] } : null;
}
const isTooShort = (password: string): boolean => password.length < MIN_PASSWORD_LENGTH;
const TOO_SHORT = `密碼至少要 ${MIN_PASSWORD_LENGTH} 個字`;

function openCreateDialog(): void {
  createForm.username = "";
  createForm.password = "";
  createForm.display_name = "";
  createForm.role = "viewer";
  createProblem.value = null;
  createDialogOpen.value = true;
}

async function onCreateSubmit(): Promise<void> {
  createProblem.value = toCorrect(
    !createForm.username.trim() && "請填帳號",
    !createForm.display_name.trim() && "請填顯示名稱",
    isTooShort(createForm.password) && TOO_SHORT,
  );
  if (createProblem.value) return;
  creating.value = true;
  try {
    await apiClient.post("/admin/users", createForm);
    ElMessage.success("已建立帳號。");
    createDialogOpen.value = false;
    await load();
  } catch (err) {
    createProblem.value = describeError(err);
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
  editProblem.value = null;
  editDialogOpen.value = true;
}

async function onEditSubmit(): Promise<void> {
  if (!editTarget.value) return;
  editProblem.value = toCorrect(
    !editForm.display_name.trim() && "請填顯示名稱",
    editForm.password !== "" && isTooShort(editForm.password) && TOO_SHORT,
  );
  if (editProblem.value) return;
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
    editProblem.value = describeError(err);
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
  } catch (err) {
    ElMessage.error(errorText(err));
  }
}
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

    <LoadProblem
      :problem="problem"
      @retry="load"
    />

    <div
      v-if="!problem"
      class="surface-card"
    >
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
            <span class="nowrap">{{ formatDateTime(row.created_at, "—") }}</span>
          </template>
        </el-table-column>
        <el-table-column label="最後登入">
          <template #default="{ row }">
            <span class="nowrap">{{ formatDateTime(row.last_login_at, "—") }}</span>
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
      <SaveProblem :problem="createProblem" />
      <el-form
        label-position="top"
        @submit.prevent="onCreateSubmit"
      >
        <el-form-item label="帳號">
          <el-input
            v-model="createForm.username"
            maxlength="50"
            autocomplete="off"
          />
        </el-form-item>
        <el-form-item label="顯示名稱">
          <el-input
            v-model="createForm.display_name"
            maxlength="50"
          />
        </el-form-item>
        <el-form-item :label="`密碼（至少 ${MIN_PASSWORD_LENGTH} 個字）`">
          <el-input
            v-model="createForm.password"
            type="password"
            show-password
            autocomplete="new-password"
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
      <SaveProblem :problem="editProblem" />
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
          <el-input
            v-model="editForm.display_name"
            maxlength="50"
          />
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
        <el-form-item :label="`重設密碼（至少 ${MIN_PASSWORD_LENGTH} 個字，留空就不改）`">
          <el-input
            v-model="editForm.password"
            type="password"
            show-password
            autocomplete="new-password"
          />
          <span
            v-if="!isEditingSelf"
            class="page-hint"
          >重設會解除鎖定，並讓對方在所有裝置上用新密碼重新登入。</span>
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
