import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../lib/apiClient";
import type { CalibrationResponse } from "../types/api";

export function useCalibration() {
  return useQuery({
    queryKey: ["calibration"],
    queryFn: () => apiFetch<CalibrationResponse>("/v1/calibration"),
  });
}
