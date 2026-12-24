import { isAxiosError } from "axios";
import { defineStore } from "pinia";
import { computed, ref } from "vue";

import { apiClient } from "@/api/client";
import type { CurrentUser } from "@/types/api";
import { type ApiProblem, describeError } from "@/utils/apiError";

export const useAuthStore = defineStore("auth", () => {
  const user = ref<CurrentUser | null>(null);
  const loading = ref(false);
  // Flips to true once it is known who (if anyone) is logged in, so the
  // router guard knows it's safe to redirect an unauthenticated visitor to
  // /login instead of doing it mid-flight during the very first load. Stays
  // false when the server could not be asked: the next navigation asks again.
  const initialized = ref(false);
  // Why it could not be asked; shown on the login page, which is where a
  // visitor ends up in that case.
  const startProblem = ref<ApiProblem | null>(null);

  // Viewers may look at everything and change nothing. The backend enforces
  // that; the pages use this to not offer it in the first place.
  const canEdit = computed(() => user.value?.role === "editor" || user.value?.role === "admin");

  function setUser(value: CurrentUser | null): void {
    user.value = value;
    initialized.value = true;
    startProblem.value = null;
  }

  async function fetchMe(): Promise<void> {
    loading.value = true;
    try {
      const { data } = await apiClient.get<CurrentUser>("/auth/me");
      setUser(data);
    } catch (err) {
      if (isAxiosError(err) && err.response?.status === 401) {
        setUser(null);
      } else {
        user.value = null;
        startProblem.value = describeError(err);
      }
    } finally {
      loading.value = false;
    }
  }

  async function login(username: string, password: string): Promise<void> {
    const { data } = await apiClient.post<CurrentUser>("/auth/login", { username, password });
    setUser(data);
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
      setUser(null);
    }
  }

  return { user, loading, initialized, startProblem, canEdit, setUser, fetchMe, login, logout };
});
