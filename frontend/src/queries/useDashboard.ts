import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../lib/apiClient";
import type { DashboardResponse } from "../types/api";

/**
 * GET /v1/dashboard - watchlist-only quotes (prices, volume, the cached 5d belief summary). Used
 * by the Dashboard page only to fill in Last/Change for symbols that happen to be on the
 * watchlist; the table's row set comes from `useScreener`, not this hook.
 */
export function useDashboardQuotes() {
  return useQuery({
    queryKey: ["dashboard"],
    queryFn: () => apiFetch<DashboardResponse>("/v1/dashboard"),
    refetchInterval: 5_000,
  });
}
