import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DashboardPage } from "./DashboardPage";
import type { DashboardResponse, ScreenerResponse } from "../types/api";

function renderDashboard() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const emptyDashboard: DashboardResponse = { market_status: "closed", quotes: [], seq: 0 };

function mockFetchSequence(responses: Array<{ ok: boolean; status?: number; json: unknown }>) {
  let call = 0;
  globalThis.fetch = vi.fn().mockImplementation(() => {
    const response = responses[Math.min(call, responses.length - 1)];
    call += 1;
    return Promise.resolve({
      ok: response.ok,
      status: response.status ?? (response.ok ? 200 : 500),
      json: () => Promise.resolve(response.json),
    });
  }) as unknown as typeof fetch;
}

describe("DashboardPage", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows a loading placeholder before data arrives", () => {
    globalThis.fetch = vi.fn(() => new Promise(() => {})) as unknown as typeof fetch; // never resolves
    renderDashboard();
    expect(screen.getByRole("status")).toBeInTheDocument();
  });

  it("shows the empty-state copy when the screener returns no rows", async () => {
    const empty: ScreenerResponse = { horizon: 5, rerate: [], derate: [], no_edge: 0 };
    mockFetchSequence([
      { ok: true, json: empty }, // screener
      { ok: true, json: emptyDashboard }, // dashboard quotes
    ]);
    renderDashboard();
    await waitFor(() => expect(screen.getByText(/no screener rows yet/i)).toBeInTheDocument());
  });

  it("says no symbol has an edge, and how many are marked no edge, when every belief is no edge", async () => {
    const allNoEdge: ScreenerResponse = { horizon: 5, rerate: [], derate: [], no_edge: 50 };
    mockFetchSequence([
      { ok: true, json: allNoEdge },
      { ok: true, json: emptyDashboard },
    ]);
    renderDashboard();
    await waitFor(() => expect(screen.getByText(/no symbol has an edge/i)).toBeInTheDocument());
    expect(screen.getByText(/50 symbols are marked no edge/i)).toBeInTheDocument();
    expect(screen.queryByText(/has not produced beliefs/i)).not.toBeInTheDocument();
  });

  it("shows an error state with a retry button when the screener request fails", async () => {
    mockFetchSequence([{ ok: false, status: 500, json: { detail: "boom" } }]);
    renderDashboard();
    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    expect(screen.getByText("boom")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /retry/i })).toBeInTheDocument();
  });

  it("renders the full universe from the screener, not just the watchlist", async () => {
    const screener: ScreenerResponse = {
      horizon: 5,
      rerate: [
        {
          symbol: "RELIANCE",
          horizon: 5,
          score: 0.05,
          probabilities: { rerate: 0.5, range: 0.3, derate: 0.2 },
          no_edge: false,
          reasons: [],
        },
      ],
      derate: [
        {
          symbol: "APOLLOHOSP",
          horizon: 5,
          score: -0.03,
          probabilities: { rerate: 0.1, range: 0.6, derate: 0.3 },
          no_edge: false,
          reasons: [],
        },
      ],
      no_edge: 4,
    };
    mockFetchSequence([
      { ok: true, json: screener },
      { ok: true, json: emptyDashboard },
    ]);
    renderDashboard();
    await waitFor(() => expect(screen.getByText("RELIANCE")).toBeInTheDocument());
    expect(screen.getByText("APOLLOHOSP")).toBeInTheDocument();
    expect(screen.getByText(/2 symbols with an edge/i)).toBeInTheDocument();
    expect(screen.getByText(/4 more symbols: no edge/i)).toBeInTheDocument();
  });
});
