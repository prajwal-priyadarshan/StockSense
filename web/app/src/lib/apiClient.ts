import { GATEWAY_URL } from "./config";
import { clearToken, getToken } from "./auth";
import type { ApiErrorBody } from "../types/api";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

/**
 * Thin fetch wrapper for `/v1/*`. Attaches the bearer token (UI-SPEC §6.1/§8: a 401 is an auth
 * failure, not a generic error - the caller/route guard decides whether that means "log in
 * again"). Never retries and never invents a response shape: the body is parsed and typed by the
 * caller against `src/types/api.ts`.
 */
export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const response = await fetch(`${GATEWAY_URL}${path}`, { ...init, headers });

  if (response.status === 401) {
    clearToken();
    throw new ApiError(401, "session expired");
  }

  if (!response.ok) {
    let detail = `request failed (${response.status})`;
    try {
      const body = (await response.json()) as ApiErrorBody;
      if (body?.detail) detail = body.detail;
    } catch {
      // body wasn't JSON; keep the generic detail
    }
    throw new ApiError(response.status, detail);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
