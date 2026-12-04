import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AnalysisPage } from "./AnalysisPage";

const done = {
  workflow_id: "deep-x",
  narrative: "TCS over 5 sessions: range-bound. [F1]",
  answer_source: "template",
  stages: [],
  reasons: ["partial report: no view from regime"],
  facts: ["TCS over 5 sessions: range-bound 72%."],
  partial: true,
  agents: [
    { agent: "technical", status: "ok", stance: "positive", summary: "1 price signal.", as_of: "2026-12-03", evidence: [], metrics: {} },
    { agent: "regime", status: "failed", stance: "neutral", summary: "the agent could not run", as_of: "2026-12-03", evidence: [], metrics: {} },
  ],
  challenges: [{ check: "agent_unavailable", severity: "warning", rationale: "the regime agent gave no view" }],
};

function stream(events: Array<[string, unknown]>) {
  const text = events.map(([name, data]) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`).join("");
  return new ReadableStream({
    start(controller) {
      controller.enqueue(new TextEncoder().encode(text));
      controller.close();
    },
  });
}

function mockApi() {
  const calls: string[] = [];
  globalThis.fetch = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
    calls.push(`${init?.method ?? "GET"} ${String(url).replace(/^https?:\/\/[^/]+/, "")}`);
    if (String(url).endsWith("/stream")) {
      return Promise.resolve({
        ok: true,
        status: 200,
        body: stream([
          ["stage", { stage: "run_analysts" }],
          ["stage", { stage: "agent:technical:ok" }],
          ["stage", { stage: "agent:regime:failed" }],
          ["done", done],
        ]),
      });
    }
    return Promise.resolve({ ok: true, status: 202, json: () => Promise.resolve({ workflow_id: "deep-x", status: "started" }) });
  }) as unknown as typeof fetch;
  return calls;
}

function renderPage() {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={["/stocks/TCS/analysis"]}>
        <Routes>
          <Route path="/stocks/:symbol/analysis" element={<AnalysisPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("AnalysisPage", () => {
  afterEach(() => vi.restoreAllMocks());

  it("starts a run, shows each agent finishing, then the report with its warnings", async () => {
    const calls = mockApi();
    renderPage();
    fireEvent.click(screen.getByRole("button", { name: /analyse tcs/i }));
    await waitFor(() => expect(screen.getByText(/range-bound\. \[F1\]/)).toBeInTheDocument());
    expect(calls).toEqual(["POST /v1/analysis/TCS?horizon=5", "GET /v1/analysis/runs/deep-x/stream"]);
    expect(screen.getByText("Technical Analyst: done")).toBeInTheDocument();
    expect(screen.getByText("Regime Analyst: failed")).toBeInTheDocument();
    expect(screen.getByRole("status", { name: /partial report/i })).toBeInTheDocument();
    expect(screen.getByText(/the regime agent gave no view/)).toBeInTheDocument();
    expect(screen.getByText("TCS over 5 sessions: range-bound 72%.")).toBeInTheDocument();
  });
});
