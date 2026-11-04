import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../lib/apiClient";
import type { AlertItem } from "../types/api";

export function useAlerts() {
  return useQuery({
    queryKey: ["alerts"],
    queryFn: () => apiFetch<AlertItem[]>("/v1/alerts"),
    refetchInterval: 15_000,
  });
}

export interface RuleInput {
  rule_id: string;
  expression: string;
  severity: "info" | "warning" | "critical";
  cooldown_hours: number;
}

/** POST /v1/alert-rules. There is no GET for the rule list (`alerts.py` only defines create and
 * list-alerts), so a created rule only shows up echoed back from this mutation's response, kept
 * client-side for the session - see AlertsPage's note to the user about this. */
export function useCreateRule() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: RuleInput) =>
      apiFetch<{ rule_id: string; expression: string }>("/v1/alert-rules", {
        method: "POST",
        body: JSON.stringify(input),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["alerts"] });
    },
  });
}
