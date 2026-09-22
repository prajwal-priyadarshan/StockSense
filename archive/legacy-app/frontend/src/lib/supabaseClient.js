import { createClient } from '@supabase/supabase-js';

const SUPABASE_URL = import.meta.env.VITE_SUPABASE_URL;
const SUPABASE_ANON_KEY = import.meta.env.VITE_SUPABASE_ANON_KEY;

// Auth is optional: without these two vars the app still runs (Dashboard,
// Home, and cached stock views are public), it just can't sign anyone in, so
// the gated "run live analysis" actions stay unavailable. See AuthContext.
export const isAuthConfigured = Boolean(SUPABASE_URL && SUPABASE_ANON_KEY);

if (!isAuthConfigured) {
    // eslint-disable-next-line no-console
    console.warn(
        '[StockSense] VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY are not set — sign-in is disabled.',
    );
}

export const supabase = isAuthConfigured
    ? createClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
          auth: {
              persistSession: true,
              autoRefreshToken: true,
              detectSessionInUrl: true,
          },
      })
    : null;
