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

export function getAccessToken(): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    return localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setAccessToken(token: string): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } catch {
    // Ignore storage failures in restricted contexts.
  }
}

export function setAuthTokens(
  accessToken: string,
  refreshToken?: string | null
): void {
  setAccessToken(accessToken);
  if (typeof window === "undefined") {
    return;
  }
  try {
    if (refreshToken) {
      localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, refreshToken);
    }
  } catch {
    // Ignore storage failures in restricted contexts.
  }
}

export function clearAccessToken(): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    localStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage failures in restricted contexts.
  }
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
  detail?: string | FastApiValidationIssue[];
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
    const duplicateLectureId = headers?.["x-duplicate-lecture-id"];
    const duplicateLectureTitle = headers?.["x-duplicate-lecture-title"];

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
  timeout: 30_000,
  headers: {
    "Content-Type": "application/json",
  },
});

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
}

let inFlightRefresh: Promise<string | null> | null = null;

async function rotateAccessToken(): Promise<string | null> {
  if (inFlightRefresh) {
    return inFlightRefresh;
  }
  const refreshToken = getRefreshToken();
  if (!refreshToken) {
    return null;
  }

  inFlightRefresh = axios
    .post<{ access_token: string; refresh_token?: string | null }>(
      `${API_BASE_URL}/api/v1/auth/refresh`,
      { refresh_token: refreshToken },
      { timeout: 15_000 }
    )
    .then((res) => {
      if (res.data.access_token) {
        setAuthTokens(res.data.access_token, res.data.refresh_token);
        dispatchWorkspaceEvent("auth:updated");
        return res.data.access_token;
      }
      return null;
    })
    .catch(() => null)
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
