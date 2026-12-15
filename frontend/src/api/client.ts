import axios, { type AxiosError, type InternalAxiosRequestConfig } from "axios";

export const apiClient = axios.create({
  baseURL: "/api",
  withCredentials: true,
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

// Multiple requests can 401 around the same time (e.g. a page that fires
// several API calls at once right as the access token expires); share one
// in-flight refresh instead of racing several /auth/refresh calls, since the
// refresh token is rotated on every use and the second call would otherwise
// arrive with an already-revoked cookie.
let refreshPromise: Promise<void> | null = null;

function refreshOnce(): Promise<void> {
  refreshPromise ??= apiClient
    .post("/auth/refresh")
    .then(() => undefined)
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

    if (error.response?.status === 401 && config && !config._retried && !isAuthEndpoint) {
      config._retried = true;
      try {
        await refreshOnce();
        return await apiClient(config);
      } catch {
        // Refresh itself failed (refresh cookie missing/expired/revoked):
        // fall through and let the original 401 propagate to the caller,
        // which is what sends the user back to /login (see router/index.ts).
      }
    }
    return Promise.reject(error);
  },
);
