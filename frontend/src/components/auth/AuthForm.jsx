import React, { useState } from 'react';
import { AlertCircle, CheckCircle2, Loader2, Lock, Mail } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { Button } from '../ui/Button';
import { Input } from '../ui/Input';

export function GoogleIcon(props) {
  // Google's official four-color "G" mark, kept as inline SVG so it survives
  // both themes without needing an icon-font asset.
  return (
    <svg viewBox="0 0 48 48" width="16" height="16" aria-hidden="true" {...props}>
      <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3c-1.6 4.7-6.1 8-11.3 8-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.1 8 3l5.7-5.7C34.6 6 29.6 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.7-.4-3.5z" />
      <path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.6 15.9 18.9 13 24 13c3.1 0 5.8 1.1 8 3l5.7-5.7C34.6 6 29.6 4 24 4c-7.4 0-13.8 4.1-17.1 10.2z" />
      <path fill="#4CAF50" d="M24 44c5.5 0 10.4-1.9 14.1-5.1l-6.5-5.5C29.6 35 26.9 36 24 36c-5.2 0-9.6-3.3-11.2-7.9l-6.6 5.1C9.9 39.8 16.4 44 24 44z" />
      <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.3-2.3 4.3-4.3 5.7l6.5 5.5C39.9 36.6 44 30.9 44 24c0-1.3-.1-2.7-.4-3.5z" />
    </svg>
  );
}

/**
 * The credential form shared by the /signin page and the inline LoginModal, so
 * both surfaces stay in sync.
 *
 * @param {string} mode         'sign-in' | 'sign-up' — controlled by the parent
 *                              so the surrounding chrome (heading, copy) can
 *                              change with it.
 * @param {Function} onModeChange
 * @param {Function} onSuccess  Called after a successful password sign-in. Not
 *                              called for sign-up (the user must confirm their
 *                              email first) or Google (the page redirects).
 * @param {string} [idPrefix]   Keeps input ids unique if both surfaces mount.
 * @param {string} [redirectTo] Path to return to after the Google round-trip.
 */
export function AuthForm({ mode, onModeChange, onSuccess, idPrefix = 'auth', redirectTo }) {
  const { signInWithPassword, signUpWithPassword, signInWithGoogle } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  const submit = async (event) => {
    event.preventDefault();
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      if (mode === 'sign-in') {
        await signInWithPassword(email, password);
        onSuccess?.();
      } else {
        await signUpWithPassword(email, password);
        setNotice('Account created. Check your inbox to confirm your email, then sign in.');
        onModeChange('sign-in');
      }
    } catch (err) {
      setError(err?.message || 'Something went wrong. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const withGoogle = async () => {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      await signInWithGoogle(redirectTo);
      // Supabase redirects the whole page for OAuth, so there's no local
      // success state to set here — the form simply navigates away.
    } catch (err) {
      setError(err?.message || 'Could not start Google sign-in.');
      setBusy(false);
    }
  };

  const switchMode = () => {
    setError(null);
    setNotice(null);
    setPassword('');
    onModeChange(mode === 'sign-in' ? 'sign-up' : 'sign-in');
  };

  return (
    <div>
      <Button type="button" variant="secondary" className="mb-4 w-full" onClick={withGoogle} disabled={busy}>
        <GoogleIcon />
        Continue with Google
      </Button>

      <div className="mb-4 flex items-center gap-3 text-xs uppercase tracking-[0.2em] text-muted">
        <span className="h-px flex-1 bg-border/10" />
        or
        <span className="h-px flex-1 bg-border/10" />
      </div>

      <form onSubmit={submit} className="space-y-3">
        <div className="space-y-1.5">
          <label className="text-sm font-medium text-text" htmlFor={`${idPrefix}-email`}>Email</label>
          <div className="relative">
            <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
            <Input
              id={`${idPrefix}-email`}
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="you@example.com"
              className="pl-9"
            />
          </div>
        </div>

        <div className="space-y-1.5">
          <label className="text-sm font-medium text-text" htmlFor={`${idPrefix}-password`}>Password</label>
          <div className="relative">
            <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
            <Input
              id={`${idPrefix}-password`}
              type="password"
              required
              minLength={6}
              autoComplete={mode === 'sign-in' ? 'current-password' : 'new-password'}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="••••••••"
              className="pl-9"
            />
          </div>
        </div>

        {error ? (
          <div className="flex items-start gap-2 rounded-2xl border border-rose-500/20 bg-rose-500/10 p-3 text-rose-700 dark:text-rose-100">
            <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" />
            <p className="text-xs leading-5">{error}</p>
          </div>
        ) : null}

        {notice ? (
          <div className="flex items-start gap-2 rounded-2xl border border-emerald-500/15 bg-emerald-500/10 p-3 text-emerald-700 dark:text-emerald-100">
            <CheckCircle2 className="mt-0.5 h-4 w-4 flex-shrink-0" />
            <p className="text-xs leading-5">{notice}</p>
          </div>
        ) : null}

        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
          {mode === 'sign-in' ? 'Sign in' : 'Sign up'}
        </Button>
      </form>

      <p className="mt-4 text-center text-xs text-muted">
        {mode === 'sign-in' ? (
          <>
            New here?{' '}
            <button type="button" className="font-medium text-brand-fg hover:underline" onClick={switchMode}>
              Create an account
            </button>
          </>
        ) : (
          <>
            Already have an account?{' '}
            <button type="button" className="font-medium text-brand-fg hover:underline" onClick={switchMode}>
              Sign in
            </button>
          </>
        )}
      </p>
    </div>
  );
}
