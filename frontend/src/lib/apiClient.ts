import { GATEWAY_URL } from "./config";
import { clearToken, getToken } from "./auth";
import { gatewayFetch } from "./transport";
import type { ApiErrorBody } from "../types/api";

const EFFECTFUL_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

/**
 * A fresh `Idempotency-Key` for requests that change data. The gateway requires it, and replays the
 * stored response if the same key is sent again, so a retried request cannot act twice.
 */
export function withIdempotencyKey(method: string | undefined, headers: Headers): void {
  if (EFFECTFUL_METHODS.has((method ?? "GET").toUpperCase()) && !headers.has("Idempotency-Key")) {
    headers.set("Idempotency-Key", crypto.randomUUID());
  }
}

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
  withIdempotencyKey(init.method, headers);

  const response = await gatewayFetch(`${GATEWAY_URL}${path}`, { ...init, headers });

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
