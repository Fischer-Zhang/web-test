import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "@/api/client";
import { useAuthStore } from "@/stores/auth";

vi.mock("@/api/client", () => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
  },
}));

const mockedGet = vi.mocked(apiClient.get);
const mockedPost = vi.mocked(apiClient.post);

beforeEach(() => {
  setActivePinia(createPinia());
  mockedGet.mockReset();
  mockedPost.mockReset();
});

describe("useAuthStore", () => {
  it("starts uninitialized with no user", () => {
    const auth = useAuthStore();
    expect(auth.user).toBeNull();
    expect(auth.initialized).toBe(false);
  });

  it("login() stores the returned user and marks the store initialized", async () => {
    mockedPost.mockResolvedValueOnce({
      data: { id: 1, username: "admin", display_name: "系統管理員", role: "admin" },
    });

    const auth = useAuthStore();
    await auth.login("admin", "secret");

    expect(mockedPost).toHaveBeenCalledWith("/auth/login", { username: "admin", password: "secret" });
    expect(auth.user).toEqual({ id: 1, username: "admin", display_name: "系統管理員", role: "admin" });
    expect(auth.initialized).toBe(true);
  });

  it("fetchMe() clears the user on a 401 instead of throwing", async () => {
    mockedGet.mockRejectedValueOnce({ isAxiosError: true, response: { status: 401 } });

    const auth = useAuthStore();
    await auth.fetchMe();

    expect(auth.user).toBeNull();
    expect(auth.initialized).toBe(true);
    expect(auth.startProblem).toBeNull();
  });

  it("fetchMe() doesn't mistake an unreachable server for being logged out", async () => {
    mockedGet.mockRejectedValueOnce({ isAxiosError: true, code: "ERR_NETWORK" });

    const auth = useAuthStore();
    await auth.fetchMe();
    expect(auth.initialized).toBe(false); // so the next navigation asks again
    expect(auth.startProblem?.kind).toBe("unreachable");

    mockedGet.mockResolvedValueOnce({
      data: { id: 1, username: "admin", display_name: "系統管理員", role: "admin" },
    });
    await auth.fetchMe();
    expect(auth.initialized).toBe(true);
    expect(auth.startProblem).toBeNull();
    expect(auth.user?.username).toBe("admin");
  });

  it("lets editors and admins edit, and nobody else", () => {
    const auth = useAuthStore();
    expect(auth.canEdit).toBe(false);
    for (const [role, allowed] of [
      ["viewer", false],
      ["editor", true],
      ["admin", true],
    ] as const) {
      auth.setUser({ id: 1, username: "u", display_name: "U", role });
      expect(auth.canEdit).toBe(allowed);
    }
  });

  it("logout() clears the user even if the API call itself fails", async () => {
    // mockRejectedValueOnce constructs its rejected Promise eagerly, which can
    // surface as an unhandled rejection if it sits unconsumed even briefly;
    // mockImplementationOnce only creates it once logout() actually calls in.
    mockedPost
      .mockResolvedValueOnce({
        data: { id: 1, username: "admin", display_name: "系統管理員", role: "admin" },
      })
      .mockImplementationOnce(() => Promise.reject(new Error("network error")));

    const auth = useAuthStore();
    await auth.login("admin", "secret");
    expect(auth.user).not.toBeNull();

    await auth.logout();
    expect(auth.user).toBeNull();
  });
});
