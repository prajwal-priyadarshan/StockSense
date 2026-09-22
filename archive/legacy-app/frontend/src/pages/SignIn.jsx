import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { AlertCircle, ArrowLeft, BrainCircuit, Loader2, LogIn, ShieldCheck, Sparkles, Workflow } from 'lucide-react';
import { AuthForm } from '../components/auth/AuthForm';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { useAuth } from '../context/AuthContext';

const perks = [
  { title: 'Run live analyses', description: 'Trigger the full signal pipeline on any ticker in the universe.', icon: Workflow },
  { title: 'AI-scored verdicts', description: 'Price, fundamentals, news, and Reddit sentiment folded into one call.', icon: BrainCircuit },
  { title: 'Your session, secured', description: 'Sign-in is handled by Supabase — tokens refresh automatically.', icon: ShieldCheck },
];

export default function SignIn({ defaultMode = 'sign-in' }) {
  const { isAuthConfigured, isDemoMode, user, loading } = useAuth();
  const [mode, setMode] = useState(defaultMode);
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    setMode(defaultMode);
  }, [defaultMode]);

  // Where to land once signed in: whatever route sent the user here, falling
  // back to the dashboard. Never bounce back to /signin itself — that would
  // loop when the header's sign-in button is pressed from this very page.
  const requested = location.state?.from;
  const from = !requested || requested.startsWith('/signin') || requested.startsWith('/signup') ? '/dashboard' : requested;

  useEffect(() => {
    if (user) navigate(from, { replace: true });
  }, [user, from, navigate]);

  const heading = mode === 'sign-in' ? 'Welcome back' : 'Create your account';
  const subheading =
    mode === 'sign-in'
      ? 'Sign in to run live AI analyses on Indian equities.'
      : 'Takes a few seconds — confirm your email and you are in.';

  return (
    <div className="grid gap-6 lg:grid-cols-[1.05fr_0.95fr] lg:items-stretch">
      <motion.section
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.35 }}
        className="hidden rounded-3xl border border-border/10 bg-overlay/[0.04] p-8 lg:flex lg:flex-col lg:justify-between"
      >
        <div className="space-y-5">
          <Badge variant="brand" className="w-fit">
            <Sparkles className="mr-1 h-3.5 w-3.5" />
            StockSense AI
          </Badge>
          <h2 className="max-w-md text-3xl font-semibold tracking-tight text-balance">
            Sign in to unlock the live intelligence layer.
          </h2>
          <p className="max-w-md text-sm leading-6 text-text/72">
            Browsing the dashboard and cached stock views is open to everyone. An account is what lets you run a fresh
            analysis against live market data.
          </p>
        </div>

        <div className="mt-8 grid gap-3">
          {perks.map((perk) => {
            const Icon = perk.icon;
            return (
              <div key={perk.title} className="flex items-start gap-3 rounded-2xl border border-border/10 bg-overlay/5 p-4">
                <div className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-xl bg-brand-500/15 text-brand-fg">
                  <Icon className="h-4 w-4" />
                </div>
                <div>
                  <p className="text-sm font-medium text-text">{perk.title}</p>
                  <p className="mt-1 text-xs leading-5 text-muted">{perk.description}</p>
                </div>
              </div>
            );
          })}
        </div>
      </motion.section>

      <motion.section
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4, delay: 0.05 }}
        className="flex items-center justify-center"
      >
        <div className="glass-panel w-full max-w-md rounded-3xl p-6 sm:p-8">
          <div className="mb-6 flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-brand-500/15 text-brand-fg">
              <LogIn className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-xl font-semibold tracking-tight text-text">{heading}</h1>
              <p className="mt-0.5 text-xs leading-5 text-muted">{subheading}</p>
            </div>
          </div>

          {isDemoMode && (
            <div className="mb-4 flex items-start gap-2.5 rounded-2xl border border-blue-500/20 bg-blue-500/10 p-3 text-blue-700 dark:text-blue-100">
              <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" />
              <div>
                <p className="text-xs font-semibold leading-5">Demo Auth Mode Active</p>
                <p className="mt-0.5 text-2xs leading-4 text-blue-600/80 dark:text-blue-200/80">
                  Supabase environment variables are not configured. You can sign in or register with any credentials to explore auth-gated features.
                </p>
              </div>
            </div>
          )}

          {!isAuthConfigured ? (
            <div className="flex items-start gap-2 rounded-2xl border border-amber-500/20 bg-amber-500/10 p-3 text-amber-700 dark:text-amber-100">
              <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" />
              <p className="text-xs leading-5">
                Sign-in is not configured for this deployment. Set <code>VITE_SUPABASE_URL</code> and{' '}
                <code>VITE_SUPABASE_ANON_KEY</code> to enable accounts.
              </p>
            </div>
          ) : loading ? (
            <div className="flex items-center justify-center gap-2 py-10 text-sm text-muted">
              <Loader2 className="h-4 w-4 animate-spin" />
              Checking your session…
            </div>
          ) : (
            <AuthForm mode={mode} onModeChange={setMode} onSuccess={() => navigate(from, { replace: true })} idPrefix="signin" redirectTo={from} />
          )}

          <div className="mt-6 border-t border-border/10 pt-4">
            <Link to="/">
              <Button variant="ghost" size="sm" className="w-full">
                <ArrowLeft className="h-4 w-4" />
                Back to home
              </Button>
            </Link>
          </div>
        </div>
      </motion.section>
    </div>
  );
}
