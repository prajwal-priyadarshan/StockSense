import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';

/**
 * Route guard for the product surfaces (dashboard, prediction, stock detail).
 * Only the landing page and /signin are public; everything wrapped in this
 * component requires a session.
 *
 * While the session is still being restored we render a placeholder instead of
 * redirecting — otherwise a signed-in user who deep-links to /dashboard, or who
 * is coming back from the Google OAuth round-trip, would be bounced to /signin
 * for the split second before Supabase resolves the session.
 */
export function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center gap-2 text-sm text-muted">
        <Loader2 className="h-4 w-4 animate-spin" />
        Checking your session…
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/signin" replace state={{ from: location.pathname + location.search }} />;
  }

  return children;
}
