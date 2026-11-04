import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { RequireAuth } from "./routes/RequireAuth";
import { LandingPage } from "./pages/LandingPage";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { StockPage } from "./pages/StockPage";
import { CalibrationPage } from "./pages/CalibrationPage";
import { AlertsPage } from "./pages/AlertsPage";
import { ChatPage } from "./pages/ChatPage";
import { TradingPage } from "./pages/TradingPage";
import { SettingsPage } from "./pages/SettingsPage";

export function App() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/*"
        element={
          <RequireAuth>
            <AppShell>
              <Routes>
                <Route path="/" element={<Navigate to="/dashboard" replace />} />
                <Route path="/dashboard" element={<DashboardPage />} />
                <Route path="/stocks/:symbol" element={<StockPage />} />
                <Route path="/calibration" element={<CalibrationPage />} />
                <Route path="/alerts" element={<AlertsPage />} />
                <Route path="/chat" element={<ChatPage />} />
                <Route path="/trading" element={<TradingPage />} />
                <Route path="/settings" element={<SettingsPage />} />
                <Route path="*" element={<Navigate to="/dashboard" replace />} />
              </Routes>
            </AppShell>
          </RequireAuth>
        }
      />
    </Routes>
  );
}
