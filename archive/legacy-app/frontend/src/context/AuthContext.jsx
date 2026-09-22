import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { isAuthConfigured as supabaseConfigured, supabase } from '../lib/supabaseClient';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const isDemoMode = !supabaseConfigured;
  const isAuthConfigured = true; // Auth operations are supported either via Supabase or via Demo mode

  const [session, setSession] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loginOpen, setLoginOpen] = useState(false);
  // Shown inside the login modal, e.g. "Sign in to run a live analysis."
  const [loginReason, setLoginReason] = useState(null);

  useEffect(() => {
    if (isDemoMode) {
      const mockSession = localStorage.getItem('stocksense-mock-session');
      if (mockSession) {
        try {
          setSession(JSON.parse(mockSession));
        } catch (e) {
          localStorage.removeItem('stocksense-mock-session');
        }
      }
      setLoading(false);
      return undefined;
    }

    supabase.auth.getSession().then(({ data }) => {
      setSession(data.session);
      setLoading(false);
    });

    const { data: subscription } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      setSession(nextSession);
      setLoading(false);
    });

    return () => subscription.subscription.unsubscribe();
  }, [isDemoMode]);

  const openLogin = useCallback((reason) => {
    setLoginReason(reason || null);
    setLoginOpen(true);
  }, []);
  const closeLogin = useCallback(() => setLoginOpen(false), []);

  const signInWithPassword = useCallback(async (email, password) => {
    if (isDemoMode) {
      if (!email || !password || password.length < 6) {
        throw new Error('Please enter a valid email and password (minimum 6 characters).');
      }
      const accounts = JSON.parse(localStorage.getItem('stocksense-mock-accounts') || '[]');
      if (accounts.length > 0) {
        const found = accounts.find(acc => acc.email === email && acc.password === password);
        if (!found) {
          throw new Error('Invalid email or password for mock demo user.');
        }
      }
      const mockUser = { id: `mock-user-${Date.now()}`, email, role: 'authenticated' };
      const nextSession = { access_token: 'mock-jwt-token', user: mockUser };
      localStorage.setItem('stocksense-mock-session', JSON.stringify(nextSession));
      setSession(nextSession);
      return;
    }

    const { error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) throw error;
  }, [isDemoMode]);

  const signUpWithPassword = useCallback(async (email, password) => {
    if (isDemoMode) {
      if (!email || !password || password.length < 6) {
        throw new Error('Please enter a valid email and password (minimum 6 characters).');
      }
      const accounts = JSON.parse(localStorage.getItem('stocksense-mock-accounts') || '[]');
      if (accounts.some(acc => acc.email === email)) {
        throw new Error('User already exists in demo mode database.');
      }
      accounts.push({ email, password });
      localStorage.setItem('stocksense-mock-accounts', JSON.stringify(accounts));
      return;
    }

    const { error } = await supabase.auth.signUp({ email, password });
    if (error) throw error;
  }, [isDemoMode]);

  /** @param {string} [redirectPath] In-app path to return to after the OAuth
   * round-trip, e.g. '/dashboard'. Defaults to the app root. */
  const signInWithGoogle = useCallback(async (redirectPath) => {
    if (isDemoMode) {
      const mockUser = { id: `mock-user-google-${Date.now()}`, email: 'google.demo@stocksense.ai', role: 'authenticated' };
      const nextSession = { access_token: 'mock-jwt-token', user: mockUser };
      localStorage.setItem('stocksense-mock-session', JSON.stringify(nextSession));
      setSession(nextSession);
      if (redirectPath) {
        window.location.href = redirectPath;
      } else {
        window.location.reload();
      }
      return;
    }

    const redirectTo = redirectPath
      ? new URL(redirectPath, window.location.origin).toString()
      : window.location.origin;
    const { error } = await supabase.auth.signInWithOAuth({
      provider: 'google',
      options: { redirectTo },
    });
    if (error) throw error;
  }, [isDemoMode]);

  const signOut = useCallback(async () => {
    if (isDemoMode) {
      localStorage.removeItem('stocksense-mock-session');
      setSession(null);
      return;
    }
    await supabase.auth.signOut();
  }, [isDemoMode]);

  /** Bearer token for the current session, or null when signed out. Read this
   * lazily at request time (rather than caching the string in state) so a
   * refreshed token is always used. */
  const getAccessToken = useCallback(async () => {
    if (isDemoMode) {
      const mockSession = localStorage.getItem('stocksense-mock-session');
      if (mockSession) {
        try {
          return JSON.parse(mockSession).access_token || null;
        } catch (e) {
          return null;
        }
      }
      return null;
    }
    const { data } = await supabase.auth.getSession();
    return data.session?.access_token ?? null;
  }, [isDemoMode]);

  const value = useMemo(
    () => ({
      isAuthConfigured,
      isDemoMode,
      user: session?.user ?? null,
      session,
      loading,
      loginOpen,
      loginReason,
      openLogin,
      closeLogin,
      signInWithPassword,
      signUpWithPassword,
      signInWithGoogle,
      signOut,
      getAccessToken,
    }),
    [isAuthConfigured, isDemoMode, session, loading, loginOpen, loginReason, openLogin, closeLogin, signInWithPassword, signUpWithPassword, signInWithGoogle, signOut, getAccessToken],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>');
  return ctx;
}
