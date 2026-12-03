import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../lib/apiClient";
import type { DashboardResponse } from "../types/api";

/**
 * GET /v1/dashboard?scope=universe - a quote (price, day change, live or last close) for every
 * symbol, used by the Dashboard page to fill in Last and Change; the table's rows come from
 * `useScreener`. Live ticks for watched symbols patch this cache between polls.
 */
export function useDashboardQuotes(horizon: number) {
  return useQuery({
    queryKey: ["dashboard", horizon],
    queryFn: () => apiFetch<DashboardResponse>(`/v1/dashboard?scope=universe&horizon=${horizon}`),
    refetchInterval: 15_000,
  });
}
