import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../lib/apiClient";
import type { ReliabilityResponse } from "../types/generated";

/** GET /v1/reliability: how much each evidence source is trusted, and the tempering (E-34). */
export function useReliability() {
  return useQuery({
    queryKey: ["reliability"],
    queryFn: () => apiFetch<ReliabilityResponse>("/v1/reliability"),
  });
}
