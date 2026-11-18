import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { AUTH_ENABLED } from "../lib/config";
import { useAuth } from "../lib/AuthContext";
import { ApiError } from "../lib/apiClient";
import { copy } from "../copy";

/**
 * UI-SPEC §6.1: single-column, 360px, centred, one submit button, errors inline above the button
 * in `--down`.
 *
 * Deviation from the spec, deliberately: the spec describes an email+password login with a
 * separate Register page. The real gateway (`services/gateway/src/stocksense_gateway/routers/
 * auth.py`) is single-user and password-only - `LoginRequest` has no email field, and there is no
 * `/v1/auth/register` route (TRD §7.1: "single-user in v1"). Building an email field or a
 * register page here would be UI that calls nothing. This matches
 * `tools/dev-dashboard/app.js`'s login mechanism (password only, bearer token stored client-side).
 */
export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (!AUTH_ENABLED) return <Navigate to="/dashboard" replace />;

  const from = (location.state as { from?: Location })?.from?.pathname ?? "/dashboard";

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? copy.loginFailed : copy.unexpectedError("n/a"));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      style={{
        minHeight: "100%",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        background: "var(--bg)",
      }}
    >
      <form
        onSubmit={handleSubmit}
        style={{ width: 360, display: "flex", flexDirection: "column", gap: "var(--s-3)" }}
      >
        <h1 style={{ fontSize: "var(--fs-xl)", margin: 0 }}>StockSense</h1>
        {error && (
          <p role="alert" style={{ color: "var(--down)", margin: 0 }}>
            {error}
          </p>
        )}
        <label style={{ display: "flex", flexDirection: "column", gap: "var(--s-1)" }}>
          <span className="muted">Password</span>
          <input
            type="password"
            autoFocus
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            style={{
              padding: "var(--s-2)",
              border: "var(--border-w) solid var(--border-strong)",
              borderRadius: "var(--radius)",
              background: "var(--bg)",
              color: "var(--text)",
            }}
          />
        </label>
        <button
          type="submit"
          disabled={submitting}
          style={{
            padding: "var(--s-2)",
            border: "var(--border-w) solid var(--border-strong)",
            borderRadius: "var(--radius)",
            background: "var(--text)",
            color: "var(--bg)",
            cursor: "pointer",
          }}
        >
          {submitting ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </div>
  );
}
