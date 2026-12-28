import axios, {
  type AxiosError,
  type AxiosRequestConfig,
  type InternalAxiosRequestConfig,
  isAxiosError,
} from "axios";

import type { CurrentUser } from "@/types/api";

export const apiClient = axios.create({
  baseURL: "/api",
  withCredentials: true,
  // Far longer than anything here takes. Without a limit a request to a hung
  // server would leave the page spinning forever, with nothing to click.
  timeout: 60_000,
  headers: {
    // Required by the backend's CSRF middleware (see backend/app/main.py):
    // a real cross-site request can't set a custom header without triggering
    // a CORS preflight this API doesn't allow, so this alone rules out the
    // classic "foreign page silently POSTs using the browser's cookies" CSRF.
    "X-Requested-With": "web",
  },
});

interface RetryableConfig extends InternalAxiosRequestConfig {
  _retried?: boolean;
}

interface SessionHandlers {
  /** The session is over: the next step is logging in again. */
  expired: () => void;
  /** A new access token was issued; the account may have changed meanwhile
   * (a new role, another user logged in from a second tab). */
  refreshed: (user: CurrentUser) => void;
}

// Set by main.ts. The router and the auth store both need this module, so it
// can't import them in turn.
let handlers: SessionHandlers | null = null;

export function onSessionChange(h: SessionHandlers): void {
  handlers = h;
}

// Multiple requests can 401 around the same time (e.g. a page that fires
// several API calls at once right as the access token expires); share one
// in-flight refresh instead of racing several /auth/refresh calls, since the
// refresh token is rotated on every use and the second call would otherwise
// arrive with an already-revoked cookie.
let refreshPromise: Promise<void> | null = null;

function refreshOnce(): Promise<void> {
  refreshPromise ??= apiClient
    .post<CurrentUser>("/auth/refresh")
    .then(({ data }) => handlers?.refreshed(data))
    .finally(() => {
      refreshPromise = null;
    });
  return refreshPromise;
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const config = error.config as RetryableConfig | undefined;
    const isAuthEndpoint = config?.url === "/auth/login" || config?.url === "/auth/refresh";
    if (error.response?.status !== 401 || !config || isAuthEndpoint) return Promise.reject(error);

    if (!config._retried) {
      config._retried = true;
      try {
        await refreshOnce();
      } catch (refreshError) {
        // Not being able to ask is not the same as being logged out: with the
        // server briefly gone, report that, and keep the session.
        if (!isAxiosError(refreshError) || refreshError.response?.status !== 401) {
          return Promise.reject(refreshError);
        }
        handlers?.expired();
        return Promise.reject(error);
      }
      return apiClient(config);
    }
    handlers?.expired();
    return Promise.reject(error);
  },
);

/**
 * The part of the API that belongs to one function of the site:
 * `functionApi("param-console").get("/grids")` asks for /api/param-console/grids.
 */
export function functionApi(key: string) {
  const at = (url: string): string => `/${key}${url}`;
  return {
    get: <T>(url: string, config?: AxiosRequestConfig) => apiClient.get<T>(at(url), config),
    post: <T>(url: string, data?: unknown) => apiClient.post<T>(at(url), data),
    put: <T>(url: string, data?: unknown) => apiClient.put<T>(at(url), data),
    delete: <T>(url: string) => apiClient.delete<T>(at(url)),
  };
}
