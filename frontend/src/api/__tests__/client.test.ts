import { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiClient, functionApi, onSessionChange } from "@/api/client";
import { describeError } from "@/utils/apiError";

// The real axios instance and interceptor, with only the network replaced.
type Answer = { status: number; data?: unknown } | "no network";

const calls: string[] = [];
let answer: (url: string, nth: number) => Answer;

apiClient.defaults.adapter = async (config: InternalAxiosRequestConfig): Promise<AxiosResponse> => {
  const url = config.url ?? "";
  calls.push(url);
  const a = answer(url, calls.filter((c) => c === url).length);
  if (a === "no network") throw new AxiosError("Network Error", "ERR_NETWORK", config);
  const response = { ...a, data: a.data, statusText: "", headers: {}, config } as AxiosResponse;
  if (a.status >= 400) throw new AxiosError(`HTTP ${a.status}`, undefined, config, null, response);
  return response;
};

const expired = vi.fn();
const refreshed = vi.fn();
const USER = { id: 1, username: "a", display_name: "A", role: "editor" };

beforeEach(() => {
  calls.length = 0;
  expired.mockReset();
  refreshed.mockReset();
  onSessionChange({ expired, refreshed });
});

describe("when the access token has run out", () => {
  it("refreshes once for all requests that were under way, and repeats them", async () => {
    answer = (url, nth) =>
      url === "/auth/refresh" ? { status: 200, data: USER } : { status: nth === 1 ? 401 : 200, data: url };
    const results = await Promise.all([apiClient.get("/a"), apiClient.get("/b")]);
    expect(results.map((r) => r.data)).toEqual(["/a", "/b"]);
    expect(calls.filter((c) => c === "/auth/refresh")).toHaveLength(1);
    expect(refreshed).toHaveBeenCalledWith(USER);
    expect(expired).not.toHaveBeenCalled();
  });

  it("reports the session as over when refreshing is refused", async () => {
    answer = () => ({ status: 401 });
    const err = await apiClient.get("/a").catch((e: unknown) => e);
    expect(describeError(err).kind).toBe("expired");
    expect(expired).toHaveBeenCalledTimes(1);
  });

  it("reports the server as gone -- not the session -- when refreshing can't be asked", async () => {
    answer = (url) => (url === "/auth/refresh" ? "no network" : { status: 401 });
    const err = await apiClient.get("/a").catch((e: unknown) => e);
    expect(describeError(err).kind).toBe("unreachable");
    expect(expired).not.toHaveBeenCalled();
  });

  it("does not repeat a request forever", async () => {
    answer = (url) => (url === "/auth/refresh" ? { status: 200, data: USER } : { status: 401 });
    await apiClient.get("/a").catch(() => undefined);
    expect(calls).toEqual(["/a", "/auth/refresh", "/a"]);
    expect(expired).toHaveBeenCalledTimes(1);
  });

  it("leaves a failed login alone", async () => {
    answer = () => ({ status: 401 });
    await apiClient.post("/auth/login").catch(() => undefined);
    expect(calls).toEqual(["/auth/login"]);
    expect(expired).not.toHaveBeenCalled();
  });
});

it("other errors go straight to the caller", async () => {
  answer = () => ({ status: 422, data: { detail: "不行" } });
  const err = await apiClient.post("/a").catch((e: unknown) => e);
  expect(describeError(err).title).toBe("不行");
  expect(calls).toEqual(["/a"]);
});

it("a function asks below its own address, and its session is renewed like any other", async () => {
  answer = (url, nth) => (url === "/auth/refresh" ? { status: 200, data: USER } : { status: nth === 1 ? 401 : 200 });
  const api = functionApi("some-function");
  await api.get("/a", { params: { size: 1 } });
  expect(calls).toEqual(["/some-function/a", "/auth/refresh", "/some-function/a"]);
  await Promise.all([api.post("/b", {}), api.put("/c", {}), api.delete("/d")]);
  expect(calls).toEqual(expect.arrayContaining(["/some-function/b", "/some-function/c", "/some-function/d"]));
});
