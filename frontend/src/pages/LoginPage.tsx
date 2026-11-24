import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { BlackHole } from "../components/brand/BlackHole";
import { Logo } from "../components/brand/Logo";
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
    <div className="auth">
      <div className="auth-art">
        <BlackHole centerX={0.7} centerY={0.5} radius={0.2} intensity={0.6} interactive={false} />
      </div>
      <form onSubmit={handleSubmit} className="card auth-card">
        <Link to="/" className="brand" aria-label="StockSense home">
          <Logo size={26} />
          StockSense
        </Link>
        <h1>
          Welcome <span className="gradient-text">back</span>
        </h1>
        {error && (
          <p role="alert" style={{ color: "var(--down)", margin: 0 }}>
            {error}
          </p>
        )}
        <label>
          <span className="muted">Password</span>
          <input
            type="password"
            autoFocus
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </label>
        <button type="submit" disabled={submitting} className="btn-cta">
          {submitting ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </div>
  );
}
