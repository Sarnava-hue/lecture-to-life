import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";

const TOKEN_STORAGE_KEY = "lecture_to_life_access_token";
const REFRESH_TOKEN_STORAGE_KEY = "lecture_to_life_refresh_token";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") ||
  "http://localhost:8000";

export function isMockModeEnabled(): boolean {
  const flag = process.env.NEXT_PUBLIC_USE_MOCK_DATA;
  if (flag === "true") {
    return true;
  }
  if (flag === "false") {
    return false;
  }
  return process.env.NODE_ENV === "test";
}

export function dispatchWorkspaceEvent(eventName: string): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(eventName));
  }
}

let access: string | null = null;
export const SESSION_MARKER = "ltl_signed_in";

export function getAccessToken() {
  return access;
}

export function hasBrowserSession() {
  if (typeof window === "undefined") return false;
  try {
    return Boolean(localStorage.getItem(SESSION_MARKER));
  } catch {
    return !!access;
  }
}

export function setAuthTokens(token: string, sessionId?: string | null) {
  access = token;
  try {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    localStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
    if (localStorage.getItem(SESSION_MARKER) !== (sessionId || "yes")) clearWorkspaceData();
    localStorage.setItem(SESSION_MARKER, sessionId || "yes");
  } catch { /* Memory-only session */ }
}

export function workspaceKey(name: string) {
  return "ltl-work:" + localStorage.getItem(SESSION_MARKER) + ":" + name;
}

// Searches stay in memory unless the student explicitly saves them in this tab.
export const workspaceSearches = new Map<string, string>();

function clearWorkspaceData() {
  workspaceSearches.clear();
  for (const storage of [localStorage, sessionStorage]) {
    for (const key of Object.keys(storage)) if (key.startsWith("ltl-work:")) storage.removeItem(key);
  }
}

export function clearAccessToken() {
  access = null;
  try {
    localStorage.removeItem(SESSION_MARKER);
    clearWorkspaceData();
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    localStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
  } catch { /* Memory-only session */ }
}

export class ApiError extends Error {
  status: number;
  details?: unknown;
  duplicateLectureId?: string;
  duplicateLectureTitle?: string;

  constructor(
    message: string,
    status = 500,
    details?: unknown,
    duplicateLectureId?: string,
    duplicateLectureTitle?: string
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.details = details;
    this.duplicateLectureId = duplicateLectureId;
    this.duplicateLectureTitle = duplicateLectureTitle;
  }
}

interface FastApiValidationIssue {
  loc?: Array<string | number>;
  msg?: string;
}

interface FastApiErrorPayload {
  detail?: string | FastApiValidationIssue[] | { message?: string; title?: string; lectureId?: string };
  message?: string;
}

export function extractApiErrorMessage(error: unknown): ApiError {
  if (error instanceof ApiError) {
    return error;
  }

  if (axios.isAxiosError(error)) {
    const axiosErr = error as AxiosError<FastApiErrorPayload>;
    const status = axiosErr.response?.status ?? 0;
    const data = axiosErr.response?.data;
    const headers = axiosErr.response?.headers as
      | Record<string, string | undefined>
      | undefined;
    const requestId = headers?.["x-request-id"];
    if (status >= 500 && requestId) {
      const reason = typeof data?.detail === "string" ? data.detail : "Service unavailable. Try again shortly.";
      return new ApiError(`${reason} Support ID ${requestId}`, status);
    }
    const duplicateLectureId = headers?.["x-duplicate-lecture-id"];
    const duplicateLectureTitle = headers?.["x-duplicate-lecture-title"];

    if (data?.detail && typeof data.detail === "object" && !Array.isArray(data.detail)) {
      return new ApiError(data.detail.message || "Request failed", status, data, data.detail.lectureId, data.detail.title);
    }
    if (typeof data?.detail === "string") {
      return new ApiError(
        data.detail,
        status,
        data,
        duplicateLectureId,
        duplicateLectureTitle
      );
    }

    if (Array.isArray(data?.detail) && data.detail.length > 0) {
      const joined = data.detail
        .map((issue) => issue.msg || "Validation error")
        .join("; ");
      return new ApiError(joined, status, data.detail);
    }

    if (typeof data?.message === "string") {
      return new ApiError(data.message, status, data);
    }

    if (axiosErr.code === "ERR_CANCELED") {
      return new ApiError("Request was cancelled.", 0);
    }

    if (status === 0) {
      return new ApiError(
        "Could not reach the backend server. Check NEXT_PUBLIC_API_URL or CORS.",
        0
      );
    }

    return new ApiError(axiosErr.message || "Unexpected API error.", status);
  }

  if (error instanceof Error) {
    return new ApiError(error.message, 500);
  }

  return new ApiError("Unknown error occurred.", 500);
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  timeout: 75_000,
  headers: {
    "Content-Type": "application/json",
    "X-LTL-Client": "web",
  },
});

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
}

let inFlightRefresh: Promise<string | null> | null = null;

export async function rotateAccessToken(): Promise<string | null> {
  if (inFlightRefresh) {
    return inFlightRefresh;
  }
  const marker = localStorage.getItem(SESSION_MARKER);
  if (!marker) return null;
  const renew = () => axios
    .post<{ access_token: string; session_id?: string | null }>(
      `${API_BASE_URL}/api/v1/auth/refresh`,
      {},
      { timeout: 15_000, withCredentials: true, headers: { "X-LTL-Client": "web" } }
    )
    .then((res) => {
      if (localStorage.getItem(SESSION_MARKER) !== marker || (marker !== "yes" && marker !== res.data.session_id)) {
        throw new ApiError("Session changed. Reload this page.", 409);
      }
      if (res.data.access_token) {
        setAuthTokens(res.data.access_token, res.data.session_id);
        dispatchWorkspaceEvent("auth:updated");
        return res.data.access_token;
      }
      return null;
    })
    .catch((err) => {
      if (axios.isAxiosError(err) && err.response?.status === 401) return null;
      throw extractApiErrorMessage(err);
    });
  inFlightRefresh = Promise.resolve(navigator.locks ? navigator.locks.request("ltl-session", renew) : renew())
    .finally(() => {
      inFlightRefresh = null;
    });

  return inFlightRefresh;
}

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = getAccessToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const axiosErr = axios.isAxiosError(error) ? error : null;
    const originalConfig = axiosErr?.config as RetryableRequestConfig | undefined;
    const status = axiosErr?.response?.status ?? 0;
    const requestUrl = String(originalConfig?.url ?? "");

    const isPublicAuthRoute =
      requestUrl.includes("/auth/login") ||
      requestUrl.includes("/auth/register") ||
      requestUrl.includes("/auth/refresh") ||
      requestUrl.includes("/auth/forgot-password") ||
      requestUrl.includes("/auth/reset-password");

    if (
      status === 401 &&
      originalConfig &&
      !originalConfig._retry &&
      !isPublicAuthRoute &&
      !isMockModeEnabled()
    ) {
      originalConfig._retry = true;
      const freshToken = await rotateAccessToken();
      if (freshToken) {
        originalConfig.headers.Authorization = `Bearer ${freshToken}`;
        return apiClient.request(originalConfig);
      }
    }

    const normalized = extractApiErrorMessage(error);
    if (normalized.status === 401 && !isPublicAuthRoute) {
      clearAccessToken();
      dispatchWorkspaceEvent("auth:unauthorized");
    }
    return Promise.reject(normalized);
  }
);
