import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../lib/apiClient";
import type { AgentReport, AgentStance, Disagreement } from "../types/api";

export function useStockAgents(symbol: string | undefined) {
  return useQuery({
    queryKey: ["stock-agents", symbol],
    queryFn: () => apiFetch<AgentReport[]>(`/v1/stocks/${symbol}/agents`),
    enabled: Boolean(symbol),
    refetchInterval: 60_000,
  });
}

export function useAgentStances() {
  return useQuery({
    queryKey: ["agent-stances"],
    queryFn: () => apiFetch<AgentStance[]>("/v1/agents/stances"),
    refetchInterval: 60_000,
  });
}


export function useDisagreements() {
  return useQuery({
    queryKey: ["agent-disagreements"],
    queryFn: () => apiFetch<Disagreement[]>("/v1/agents/disagreements"),
    refetchInterval: 60_000,
  });
}
