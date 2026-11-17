import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../lib/apiClient";
import type { SystemStatusResponse } from "../types/api";

export function useSystemStatus() {
  return useQuery({
    queryKey: ["system-status"],
    queryFn: () => apiFetch<SystemStatusResponse>("/v1/system/status"),
    refetchInterval: 15_000,
  });
}
