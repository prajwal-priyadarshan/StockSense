import { useState } from "react";
import { apiFetch } from "../lib/apiClient";
import { sseFetch } from "../lib/sseFetch";
import { copy } from "../copy";
import type { AnalysisReport } from "../types/api";

/** Starts a deep analysis and follows it: each stage as it is reached, then the report. */
export function useAnalysisRun(symbol: string) {
  const [stages, setStages] = useState<string[]>([]);
  const [report, setReport] = useState<AnalysisReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  async function start(horizon: number) {
    setRunning(true);
    setStages([]);
    setReport(null);
    setError(null);
    try {
      const { workflow_id } = await apiFetch<{ workflow_id: string }>(
        `/v1/analysis/${symbol}?horizon=${horizon}`,
        { method: "POST" },
      );
      await sseFetch(`/v1/analysis/runs/${workflow_id}/stream`, { method: "GET" }, (evt) => {
        const payload = JSON.parse(evt.data) as AnalysisReport & { stage?: string; detail?: string };
        if (evt.event === "stage" && payload.stage) setStages((s) => [...s, payload.stage!]);
        if (evt.event === "done") setReport(payload);
        if (evt.event === "error") setError(payload.detail ?? "analysis failed");
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : copy.unexpectedError("n/a"));
    } finally {
      setRunning(false);
    }
  }

  return { start, stages, report, error, running };
}
