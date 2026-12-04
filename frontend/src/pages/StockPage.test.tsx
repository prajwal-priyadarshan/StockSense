import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { StockPage } from "./StockPage";
import type { Evidence, StockPageResponse } from "../types/api";

const stock: StockPageResponse = {
  symbol: "RELIANCE",
  quote: {
    symbol: "RELIANCE",
    ltp: 1351,
    change: 0,
    change_pct: 0,
    volume: 0,
    realized_vol: null,
    volume_z_score: null,
    belief: null,
  },
  bars_1m: [],
  forecasts: [],
  beliefs: [
    {
      horizon: 5,
      issue_date: "2026-11-24",
      probabilities: { rerate: 0.14, range: 0.72, derate: 0.13 },
      total_weight: 0.88,
      no_edge: true,
      no_edge_reasons: ["evidence has no out-of-sample value at horizon 5; the belief is the base rate"],
      top_evidence: [],
      challenges: [],
    },
  ],
};

// The intraday producer emits the same claim many times in one session, all in one cluster.
const sameClaim: Evidence = {
  evidence_key: "technical.intraday_range_expansion:weak",
  source: "technical",
  cluster_id: "2026-11-18|intraday_price_action",
  valid_date: "2026-11-18",
  half_life_sessions: 0.5,
  n_obs: null,
};

function renderStock() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/stocks/RELIANCE"]}>
        <Routes>
          <Route path="/stocks/:symbol" element={<StockPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function mockApi(evidence: Evidence[]) {
  globalThis.fetch = vi.fn().mockImplementation((url: string) => {
    const body = String(url).includes("/evidence") ? evidence : String(url).includes("/agents") ? [] : stock;
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
  }) as unknown as typeof fetch;
}

describe("StockPage", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows why a horizon has no edge, as plain text", async () => {
    mockApi([]);
    renderStock();
    expect(await screen.findByText(/evidence has no out-of-sample value at horizon 5/i)).toBeInTheDocument();
  });

  it("shows when each evidence item became known, so repeated signals can be told apart", async () => {
    mockApi([
      { ...sameClaim, known_time: "2026-11-18T05:49:02Z" },
      { ...sameClaim, known_time: "2026-11-18T09:42:02Z" },
      { ...sameClaim, known_time: null },
    ]);
    renderStock();
    expect(await screen.findByRole("columnheader", { name: "Time" })).toBeInTheDocument();
    expect(screen.getByText("11:19:02 IST")).toBeInTheDocument();
    expect(screen.getByText("15:12:02 IST")).toBeInTheDocument();
  });

  it("renders every evidence row, without key collisions, when one claim repeats in a session", async () => {
    const errors = vi.spyOn(console, "error").mockImplementation(() => {});
    mockApi([sameClaim, sameClaim, sameClaim]);
    renderStock();
    // The stored key is shown as words, never raw.
    await waitFor(() => expect(screen.getAllByText("Technical intraday range expansion")).toHaveLength(3));
    expect(screen.queryByText(/technical\./)).not.toBeInTheDocument();
    const keyWarnings = errors.mock.calls.filter((call) => String(call[0]).includes("same key"));
    expect(keyWarnings).toHaveLength(0);
  });
});
