import { formatDateIst, formatTimestampIst } from "../../lib/format";
import type { SystemStatusResponse } from "../../types/api";

/**
 * How old the daily data is, in the top bar, so a stalled daily run can never go unnoticed. Stale
 * (a whole trading day missing) is said in words as well as colour.
 */
export function DataAge({ data }: { data: SystemStatusResponse["data"] }) {
  if (!data) return null;
  const date = data.latest_session ? formatDateIst(`${data.latest_session}T15:30:00+05:30`).slice(0, 6) : "none";
  const behind = data.sessions_behind;
  const lastRun = data.last_run_finished_at
    ? `Last daily run for ${data.last_run_date} finished ${formatTimestampIst(data.last_run_finished_at)}`
    : "No completed daily run recorded yet";
  return (
    <span className={`pill ${data.stale ? "down" : ""}`} title={lastRun}>
      Data {date}
      {data.stale && behind > 0 ? `, ${behind} ${behind === 1 ? "day" : "days"} behind` : ""}
    </span>
  );
}
