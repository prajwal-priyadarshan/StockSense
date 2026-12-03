import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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

  it("opens on the 1-day horizon and offers 1d, 5d and 20d", async () => {
    const empty: ScreenerResponse = { horizon: 1, rerate: [], derate: [], no_edge: 50 };
    mockFetchSequence([
      { ok: true, json: empty },
      { ok: true, json: emptyDashboard },
    ]);
    renderDashboard();
    const oneDay = await screen.findByRole("button", { name: "1d" });
    expect(oneDay).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "5d" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("button", { name: "20d" })).toHaveAttribute("aria-pressed", "false");
    const urls = (globalThis.fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/v1/screener?horizon=1"))).toBe(true);
  });

  it("loads the chosen horizon when a switcher button is pressed, even from an empty list", async () => {
    // Answer by URL, not by call order: the page asks for a different horizon after the click.
    globalThis.fetch = vi.fn().mockImplementation((url: string) => {
      const horizon = /horizon=(\d+)/.exec(String(url))?.[1];
      const body = String(url).includes("/v1/screener")
        ? { horizon: Number(horizon), rerate: [], derate: [], no_edge: 50 }
        : emptyDashboard;
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
    }) as unknown as typeof fetch;
    renderDashboard();
    fireEvent.click(await screen.findByRole("button", { name: "5d" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "5d" })).toHaveAttribute("aria-pressed", "true"));
    await waitFor(() => {
      const urls = (globalThis.fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.map((c) => String(c[0]));
      expect(urls.some((u) => u.includes("/v1/screener?horizon=5"))).toBe(true);
    });
    expect(await screen.findByText(/no symbol has an edge at 5d/i)).toBeInTheDocument();
  });

  it("names the horizon in the table's view column", async () => {
    const screener: ScreenerResponse = {
      horizon: 1,
      rerate: [
        {
          symbol: "RELIANCE",
          horizon: 1,
          score: 0.05,
          probabilities: { rerate: 0.5, range: 0.3, derate: 0.2 },
          no_edge: false,
          reasons: [],
        },
      ],
      derate: [],
      no_edge: 0,
    };
    mockFetchSequence([
      { ok: true, json: screener },
      { ok: true, json: emptyDashboard },
    ]);
    renderDashboard();
    expect(await screen.findByRole("columnheader", { name: "1d view" })).toBeInTheDocument();
    expect(screen.getByText(/1 symbol at 1d/i)).toBeInTheDocument();
    expect(screen.getByText(/1 pass the checks, 0 no edge/i)).toBeInTheDocument();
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
    expect(screen.getByText(/2 pass the checks/i)).toBeInTheDocument();
  });

  it("lists every symbol, no-edge ones included, largest move first, when the gateway sends items", async () => {
    const item = (symbol: string, shift: number, noEdge: boolean) => ({
      symbol,
      horizon: 5,
      score: 0,
      probabilities: { rerate: 0.16, range: 0.68, derate: 0.16 },
      no_edge: noEdge,
      reasons: noEdge ? ["evidence has no out-of-sample value at horizon 5"] : [],
      shift,
    });
    const screener: ScreenerResponse = {
      horizon: 5,
      rerate: [],
      derate: [],
      no_edge: 3,
      items: [item("TCS", 0.01, true), item("INFY", 0.08, true), item("SBIN", 0.03, true)],
    };
    mockFetchSequence([
      { ok: true, json: screener },
      { ok: true, json: emptyDashboard },
    ]);
    renderDashboard();
    await waitFor(() => expect(screen.getByText("INFY")).toBeInTheDocument());
    const order = screen.getAllByRole("row").slice(1).map((r) => r.querySelector("td")?.textContent);
    expect(order).toEqual(["INFY", "SBIN", "TCS"]);
    expect(screen.getByText("8.0 pts")).toBeInTheDocument();
    // The page opens on 1d; the note names the horizon on screen.
    expect(screen.getByText(/no symbol has an edge at 1d/i)).toBeInTheDocument();
    expect(screen.queryByText(/no screener rows yet/i)).not.toBeInTheDocument();
  });
});
