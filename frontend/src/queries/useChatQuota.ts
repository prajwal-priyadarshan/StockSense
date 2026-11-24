import { useQuery, type QueryClient } from "@tanstack/react-query";

export interface ChatQuota {
  limit: number;
  remaining: number;
}

const KEY = ["chat-quota"] as const;

/** The chat page writes the quota the gateway reports with each answer; the sidebar reads it. */
export function setChatQuota(client: QueryClient, quota: ChatQuota): void {
  client.setQueryData(KEY, quota);
}

export function useChatQuota(): ChatQuota | undefined {
  // Never fetches: the gateway has no quota endpoint, only an event on each chat answer.
  const { data } = useQuery<ChatQuota | null>({
    queryKey: KEY,
    queryFn: () => null,
    enabled: false,
    staleTime: Infinity,
  });
  return data ?? undefined;
}
