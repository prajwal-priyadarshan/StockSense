import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../lib/apiClient";
import type { ScreenerResponse } from "../types/api";

/**
 * GET /v1/screener - the dashboard's data source for the full universe (not GET /v1/dashboard,
 * which only returns the user's small watchlist - `WatchlistRepository.current`). `limit=200` is
 * the API's max (`screener.py`'s `Query(..., le=200)`), comfortably above the Nifty 50 universe
 * this product targets (ADR-0009).
 */
export function useScreener(horizon: number) {
  return useQuery({
    queryKey: ["screener", horizon],
    queryFn: () => apiFetch<ScreenerResponse>(`/v1/screener?horizon=${horizon}&limit=200`),
    refetchInterval: 30_000,
  });
}
