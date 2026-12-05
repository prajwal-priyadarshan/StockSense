import { afterEach, describe, expect, it, vi } from "vitest";
import { detectDemoMode } from "../lib/demoMode";
import { apiFetch } from "../lib/apiClient";
import { sseFetch, type SseEvent } from "../lib/sseFetch";
import { setTransport } from "../lib/transport";
import { demoRequest } from "./server";
import { COMPANIES, HORIZONS, probabilities } from "./market";
import type { AnalysisReport, ScreenerResponse, StockPageResponse } from "../types/api";

function memory() {
  const held = new Map<string, string>();
  return { getItem: (k: string) => held.get(k) ?? null, setItem: (k: string, v: string) => void held.set(k, v) };
}

describe("illustration mode switch", () => {
  it("is off unless the build or the address asks for it", () => {
    expect(detectDemoMode(undefined, "", memory())).toBe(false);
    expect(detectDemoMode("true", "", memory())).toBe(true);
  });
  it("is remembered for the tab once asked for, and can be left", () => {
    const store = memory();
    expect(detectDemoMode(undefined, "?demo=1", store)).toBe(true);
    expect(detectDemoMode(undefined, "", store)).toBe(true);
    expect(detectDemoMode("true", "?demo=0", store)).toBe(false);
  });
});

describe("sample data", () => {
  afterEach(() => {
    setTransport((url, init) => fetch(url, init));
    vi.unstubAllGlobals();
  });

  const useDemo = () => {
    const network = vi.fn(() => Promise.reject(new Error("the network must not be used")));
    vi.stubGlobal("fetch", network);
    setTransport((url, init) => demoRequest(url, init, { delayMs: 0 }));
    return network;
  };

  const stream = async (path: string, init: RequestInit) => {
    const seen: SseEvent[] = [];
    await sseFetch(path, init, (e) => seen.push(e));
    return seen;
  };

  it("uses only made-up symbols, with probabilities that add up to one", () => {
    for (const c of COMPANIES) {
      expect(c.symbol.startsWith("DEMO")).toBe(true);
      for (const h of HORIZONS) {
        const p = probabilities(c, h);
        expect(p.rerate + p.range + p.derate).toBeCloseTo(1, 2);
        expect(Math.min(p.rerate, p.range, p.derate)).toBeGreaterThan(0);
      }
    }
  });

  it("answers every page's requests without touching the network", async () => {
    const network = useDemo();
    const paths = [
      "/v1/system/status",
      "/v1/dashboard?scope=universe&horizon=1",
      "/v1/screener?horizon=1&limit=200",
      "/v1/agents/stances",
      "/v1/agents/disagreements",
      "/v1/stocks/DEMOBANK",
      "/v1/stocks/DEMOBANK/agents",
      "/v1/stocks/DEMOBANK/evidence?days=30",
      "/v1/alerts",
      "/v1/calibration",
      "/v1/track-record",
      "/v1/reliability",
    ];
    for (const path of paths) await expect(apiFetch(path)).resolves.toBeTruthy();
    const screener = await apiFetch<ScreenerResponse>("/v1/screener?horizon=1");
    expect(screener.rerate.length).toBeGreaterThan(0);
    expect(screener.derate.length).toBeGreaterThan(0);
    expect(screener.no_edge).toBeGreaterThan(0);
    const page = await apiFetch<StockPageResponse>("/v1/stocks/DEMOSTEEL");
    expect(page.daily_closes?.length).toBeGreaterThan(100);
    expect(network).not.toHaveBeenCalled();
  });

  it("says a real symbol is not part of the illustration", async () => {
    useDemo();
    await expect(apiFetch("/v1/stocks/RELIANCE")).rejects.toMatchObject({ status: 404 });
  });

  it("streams a chat answer with its facts", async () => {
    useDemo();
    const seen = await stream("/v1/chat/sessions/demo-session/messages", {
      method: "POST",
      body: JSON.stringify({ content: "Compare DEMOTECH and DEMOSTEEL" }),
    });
    const text = seen.filter((e) => e.event === "token").map((e) => (JSON.parse(e.data) as { text: string }).text);
    expect(text.join("")).toContain("DEMOTECH against DEMOSTEEL");
    expect(seen.at(-1)?.event).toBe("done");
    expect((JSON.parse(seen.at(-1)!.data) as { facts: string[] }).facts).toHaveLength(2);
  });

  it("runs a sample deep analysis through its stages to a report", async () => {
    useDemo();
    const started = await apiFetch<{ workflow_id: string }>("/v1/analysis/DEMOTECH?horizon=5", { method: "POST" });
    const seen = await stream(`/v1/analysis/runs/${started.workflow_id}/stream`, { method: "GET" });
    expect(seen.filter((e) => e.event === "stage").length).toBeGreaterThan(5);
    const report = JSON.parse(seen.at(-1)!.data) as AnalysisReport;
    expect(report.agents).toHaveLength(6);
    expect(report.answer_source).toBe("illustration");
    expect(report.challenges.length).toBeGreaterThan(0);
  });
});
