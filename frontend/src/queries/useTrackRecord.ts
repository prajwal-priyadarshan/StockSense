import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../lib/apiClient";
import type { TrackRecordResponse } from "../types/generated";

/** GET /v1/track-record: trust over time, and stated chances against what happened. */
export function useTrackRecord() {
  return useQuery({
    queryKey: ["track-record"],
    queryFn: () => apiFetch<TrackRecordResponse>("/v1/track-record"),
  });
}
