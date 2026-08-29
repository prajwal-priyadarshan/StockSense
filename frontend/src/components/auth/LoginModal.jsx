import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { LogIn, X } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { AuthForm } from './AuthForm';

/** Inline sign-in used when a gated action (e.g. "run a live analysis") is
 * triggered mid-flow, so the user keeps their place. The full-page equivalent
 * lives at /signin and shares the same <AuthForm>. */
export function LoginModal() {
  const { loginOpen, loginReason, closeLogin } = useAuth();
  const [mode, setMode] = useState('sign-in');

  useEffect(() => {
    if (loginOpen) setMode('sign-in');
  }, [loginOpen]);

  return (
    <AnimatePresence>
      {loginOpen && (
        <motion.div className="fixed inset-0 z-50 flex items-center justify-center p-4" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
          <button
            aria-label="Close sign-in dialog"
            className="absolute inset-0 bg-black/60 backdrop-blur-sm"
            onClick={closeLogin}
          />
          <motion.div
            initial={{ opacity: 0, y: 16, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 16, scale: 0.98 }}
            transition={{ type: 'spring', stiffness: 260, damping: 26 }}
            role="dialog"
            aria-modal="true"
            className="relative w-full max-w-sm rounded-3xl border border-border/10 bg-bg p-6 shadow-soft"
          >
            <button
              className="absolute right-4 top-4 rounded-xl p-1.5 text-muted transition hover:bg-overlay/10 hover:text-text"
              onClick={closeLogin}
              aria-label="Close"
            >
              <X className="h-4 w-4" />
            </button>

            <div className="mb-5 flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-brand-500/15 text-brand-fg">
                <LogIn className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-lg font-semibold tracking-tight text-text">
                  {mode === 'sign-in' ? 'Sign in' : 'Create an account'}
                </h2>
                <p className="text-xs text-muted">
                  {loginReason || 'Required to run a live AI analysis.'}
                </p>
              </div>
            </div>

            <AuthForm mode={mode} onModeChange={setMode} onSuccess={closeLogin} idPrefix="login" />

            <p className="mt-3 text-center text-xs text-muted">
              <Link to="/signin" className="hover:underline" onClick={closeLogin}>
                Open the full sign-in page
              </Link>
            </p>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
