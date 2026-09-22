import React from 'react';
import { BrowserRouter as Router, Navigate, Route, Routes } from 'react-router-dom';
import { MotionConfig } from 'framer-motion';
import { AppShell } from './components/layout/AppShell';
import { ProtectedRoute } from './components/auth/ProtectedRoute';
import Dashboard from './pages/Dashboard';
import StockDetailPage from './pages/StockDetailPage';
import Home from './pages/Home';
import Prediction from './pages/Prediction';
import SignIn from './pages/SignIn';

function App() {
  return (
    // reducedMotion="user" makes every framer-motion animation in the tree
    // (including JS/WAAPI-driven ones the CSS prefers-reduced-motion rule in
    // index.css can't reach) respect the OS-level accessibility setting.
    <MotionConfig reducedMotion="user">
      <Router>
        <AppShell>
          <Routes>
            {/* Public: the landing page describing the project, plus auth. */}
            <Route path="/" element={<Home />} />
            <Route path="/home" element={<Navigate to="/" replace />} />
            <Route path="/signin" element={<SignIn defaultMode="sign-in" />} />
            <Route path="/signup" element={<SignIn defaultMode="sign-up" />} />

            {/* Everything else needs a session. */}
            <Route
              path="/dashboard"
              element={
                <ProtectedRoute>
                  <Dashboard />
                </ProtectedRoute>
              }
            />
            <Route
              path="/predict"
              element={
                <ProtectedRoute>
                  <Prediction />
                </ProtectedRoute>
              }
            />
            <Route
              path="/stock/:symbol"
              element={
                <ProtectedRoute>
                  <StockDetailPage />
                </ProtectedRoute>
              }
            />

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </AppShell>
      </Router>
    </MotionConfig>
  );
}

export default App;
