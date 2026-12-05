import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/app.css";
import { App } from "./App";
import { AuthProvider } from "./lib/AuthContext";
import { queryClient } from "./lib/queryClient";
import { DEMO_MODE } from "./lib/demoMode";
import { startVisitorStats } from "./lib/visitorStats";
import { DemoNotice } from "./components/layout/DemoNotice";

// The setting is read here directly, so that a build without it leaves the sample data out altogether.
if (import.meta.env.VITE_DEMO_DATA === "true") {
  // Loaded before the first render, so no request reaches a gateway.
  const { startDemo } = await import("./demo/server");
  startDemo();
  document.documentElement.dataset.demo = "";
}

if (import.meta.env.VITE_VISITOR_STATS === "true") startVisitorStats();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <App />
          {DEMO_MODE && <DemoNotice />}
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  </StrictMode>,
);
