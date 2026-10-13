import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../lib/apiClient";
import type { Evidence, StockPageResponse } from "../types/api";

export function useStockPage(symbol: string | undefined) {
  return useQuery({
    queryKey: ["stock", symbol],
    queryFn: () => apiFetch<StockPageResponse>(`/v1/stocks/${symbol}`),
    enabled: Boolean(symbol),
    refetchInterval: 10_000,
  });
}

export function useStockEvidence(symbol: string | undefined, days = 30) {
  return useQuery({
    queryKey: ["stock-evidence", symbol, days],
    queryFn: () => apiFetch<Evidence[]>(`/v1/stocks/${symbol}/evidence?days=${days}`),
    enabled: Boolean(symbol),
  });
}
