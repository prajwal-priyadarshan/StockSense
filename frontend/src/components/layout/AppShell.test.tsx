import { render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { setChatQuota } from "../../queries/useChatQuota";

const logout = vi.fn();
vi.mock("../../lib/AuthContext", () => ({ useAuth: () => ({ logout }) }));

import { AppShell } from "./AppShell";

function renderShell(client = new QueryClient({ defaultOptions: { queries: { retry: false } } })) {
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/alerts"]}>
        <AppShell>
          <p>page content</p>
        </AppShell>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return client;
}

function mockStatus(status: { feed_status: string; market_session: string; regime?: object; data?: object }) {
  globalThis.fetch = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: () => Promise.resolve({ ...status, source_health: {} }),
  }) as unknown as typeof fetch;
}

describe("AppShell", () => {
  beforeEach(() => {
    logout.mockReset();
    localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("links to every page, and marks the one you are on", () => {
    mockStatus({ feed_status: "connected", market_session: "closed" });
    renderShell();
    const nav = screen.getByRole("navigation", { name: "Primary" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((a) => [a.textContent, a.getAttribute("href")])).toEqual([
      ["Dashboard", "/dashboard"],
      ["Chat", "/chat"],
      ["Alerts", "/alerts"],
      ["Track record", "/calibration"],
    ]);
    expect(within(nav).getByRole("link", { name: "Alerts" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getByRole("link", { name: "Chat" })).not.toHaveAttribute("aria-current");
  });

  it("sends the StockSense logo back to the landing page", () => {
    mockStatus({ feed_status: "connected", market_session: "closed" });
    renderShell();
    expect(screen.getByRole("link", { name: "StockSense home" })).toHaveAttribute("href", "/");
  });

  it("renders the page it wraps", () => {
    mockStatus({ feed_status: "connected", market_session: "closed" });
    renderShell();
    expect(screen.getByText("page content")).toBeInTheDocument();
  });

  it("shows the market session and the feed state", async () => {
    mockStatus({ feed_status: "connected", market_session: "closed" });
    renderShell();
    expect(await screen.findByText("connected")).toBeInTheDocument();
    expect(screen.getByText(/NIFTY closed/)).toBeInTheDocument();
    expect(screen.queryByText("PAPER")).not.toBeInTheDocument();
  });

  it("shows the market regime when the daily run has computed one", async () => {
    mockStatus({
      feed_status: "connected",
      market_session: "closed",
      regime: { label: "calm", probability: 0.91, as_of: "2026-12-03", annualised_vol: 0.12 },
    });
    renderShell();
    expect(await screen.findByText(/Market calm/)).toBeInTheDocument();
  });

  it("shows how old the data is, and says so in words when it is stale", async () => {
    mockStatus({
      feed_status: "connected",
      market_session: "closed",
      data: { latest_session: "2026-12-01", sessions_behind: 2, stale: true },
    });
    renderShell();
    const note = await screen.findByText(/Data 01 Dec/);
    expect(note).toHaveTextContent("2 days behind");
    expect(note.className).toContain("down");
  });

  it("shows the data date plainly when it is up to date", async () => {
    mockStatus({
      feed_status: "connected",
      market_session: "closed",
      data: {
        latest_session: "2026-12-03",
        sessions_behind: 0,
        stale: false,
        last_run_date: "2026-12-03",
        last_run_finished_at: "2026-12-03T10:45:00Z",
      },
    });
    renderShell();
    const note = await screen.findByText(/Data 03 Dec/);
    expect(note).not.toHaveTextContent("behind");
    expect(note.getAttribute("title")).toContain("Last daily run");
  });

  it("reports a degraded feed in words, not only in colour", async () => {
    mockStatus({ feed_status: "down", market_session: "closed" });
    renderShell();
    expect(await screen.findByText("down")).toBeInTheDocument();
  });

  it("signs out", async () => {
    mockStatus({ feed_status: "connected", market_session: "closed" });
    renderShell();
    screen.getByRole("button", { name: /sign out/i }).click();
    expect(logout).toHaveBeenCalledTimes(1);
  });

  it("shows the chat turns left once the chat has reported them, and a dash before", async () => {
    mockStatus({ feed_status: "connected", market_session: "closed" });
    const client = renderShell();
    expect(screen.getByText("chat turns left today: —")).toBeInTheDocument();
    setChatQuota(client, { limit: 50, remaining: 42 });
    await waitFor(() => expect(screen.getByText("chat turns left today: 42 of 50")).toBeInTheDocument());
  });
});
