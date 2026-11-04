import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../lib/apiClient";
import type { KillSwitchState, OrderSummary, Proposal } from "../types/api";

export function useProposals() {
  return useQuery({
    queryKey: ["proposals"],
    queryFn: () => apiFetch<Proposal[]>("/v1/proposals"),
    refetchInterval: 10_000,
  });
}

export function useOrders() {
  return useQuery({
    queryKey: ["orders"],
    queryFn: () => apiFetch<OrderSummary[]>("/v1/orders"),
    refetchInterval: 10_000,
  });
}

export function useKillSwitch() {
  return useQuery({
    queryKey: ["killswitch"],
    queryFn: () => apiFetch<KillSwitchState>("/v1/killswitch"),
    refetchInterval: 10_000,
  });
}

export function useDecideProposal() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ proposalId, decision }: { proposalId: string; decision: "approve" | "reject" }) =>
      apiFetch(`/v1/proposals/${proposalId}/${decision}`, { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["proposals"] }),
  });
}

export function useSetKillSwitch() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { active: boolean; reason: string; password: string }) =>
      apiFetch<{ active: boolean; cancelled_orders: string[] }>("/v1/killswitch", {
        method: "POST",
        body: JSON.stringify(input),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["killswitch"] }),
  });
}
