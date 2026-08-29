import React from 'react';
import { BrowserRouter as Router, Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell';
import Dashboard from './pages/Dashboard';
import StockDetailPage from './pages/StockDetailPage';
import Home from './pages/Home';
import Prediction from './pages/Prediction';
import SignIn from './pages/SignIn';

function App() {
  return (
    <Router>
      <AppShell>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/home" element={<Navigate to="/" replace />} />
          <Route path="/signin" element={<SignIn defaultMode="sign-in" />} />
          <Route path="/signup" element={<SignIn defaultMode="sign-up" />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/predict" element={<Prediction />} />
          <Route path="/stock/:symbol" element={<StockDetailPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AppShell>
    </Router>
  );
}

export default App;
