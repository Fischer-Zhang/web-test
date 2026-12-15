import { defineStore } from "pinia";
import { ref } from "vue";

import { apiClient } from "@/api/client";

export type UserRole = "viewer" | "editor" | "admin";

export interface CurrentUser {
  id: number;
  username: string;
  display_name: string;
  role: UserRole;
}

export const useAuthStore = defineStore("auth", () => {
  const user = ref<CurrentUser | null>(null);
  const loading = ref(false);
  // Flips to true after the first /auth/me attempt settles (either way), so
  // the router guard knows it's safe to redirect an unauthenticated visitor
  // to /login instead of doing it mid-flight during the very first load.
  const initialized = ref(false);

  async function fetchMe(): Promise<void> {
    loading.value = true;
    try {
      const { data } = await apiClient.get<CurrentUser>("/auth/me");
      user.value = data;
    } catch {
      user.value = null;
    } finally {
      loading.value = false;
      initialized.value = true;
    }
  }

  async function login(username: string, password: string): Promise<void> {
    const { data } = await apiClient.post<CurrentUser>("/auth/login", { username, password });
    user.value = data;
    initialized.value = true;
  }

  async function logout(): Promise<void> {
    try {
      await apiClient.post("/auth/logout");
    } catch {
      // Best effort: even if the request itself fails (e.g. offline), still
      // fall through to clearing local state below so the UI doesn't go on
      // looking logged in -- the access token's short expiry means it stops
      // working soon regardless. A bare `finally` here would still re-throw
      // after running, which left callers like DashboardView's onLogout()
      // stuck mid-`await` instead of navigating back to /login.
    } finally {
      user.value = null;
    }
  }

  return { user, loading, initialized, fetchMe, login, logout };
});
