import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../lib/AuthContext";
import { AUTH_ENABLED } from "../lib/config";

export function RequireAuth({ children }: { children: ReactNode }) {
  const { token } = useAuth();
  const location = useLocation();

  if (AUTH_ENABLED && !token) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return children;
}
