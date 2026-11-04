/**
 * Session storage. The gateway is single-user/password-only (`auth.py`'s `LoginRequest` has no
 * email field, and there is no `/v1/auth/register`), so there is no account concept to persist
 * beyond the bearer token - the same mechanism `tools/dev-dashboard/app.js` uses, just persisted so
 * a reload doesn't force a re-login.
 */
const TOKEN_KEY = "stocksense.token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}
