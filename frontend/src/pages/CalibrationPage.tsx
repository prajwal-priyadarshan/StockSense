import { useMemo, useState } from "react";
import { useCalibration } from "../queries/useCalibration";
import { LoadingBlock } from "../components/state/LoadingBlock";
import { ErrorState } from "../components/state/ErrorState";
import { EmptyState } from "../components/state/EmptyState";
import { ApiError } from "../lib/apiClient";
import { copy } from "../copy";
import { withSampleSize } from "../lib/format";

const MIN_SAMPLE = 30; // below this the window is too small to read the coverage column at all

function windowLabel(window: number): string {
  return window >= 10_000 ? "all-history" : `${window}d`;
}

/**
 * UI-SPEC §6.7 Calibration. `GET /v1/calibration` is model-wide (no per-symbol, per-regime or
 * per-evidence-source breakdown, and no reliability-bucket data - just headline coverage/CRPS/
 * Brier per model+horizon+window), so the regime/source breakdown and the reliability diagram
 * both render the "not computed yet" placeholder rather than inventing a chart from numbers the
 * API doesn't return.
 */
export function CalibrationPage() {
  const calibration = useCalibration();
  const [horizon, setHorizon] = useState<number | "all">("all");

  const horizons = useMemo(() => {
    const set = new Set((calibration.data?.windows ?? []).map((w) => w.horizon));
    return [...set].sort((a, b) => a - b);
  }, [calibration.data]);

  const rows = useMemo(() => {
    const all = calibration.data?.windows ?? [];
    return horizon === "all" ? all : all.filter((w) => w.horizon === horizon);
  }, [calibration.data, horizon]);

  if (calibration.isLoading) return <LoadingBlock height={420} label="Loading calibration" />;

  if (calibration.isError) {
    const detail = calibration.error instanceof ApiError ? calibration.error.detail : copy.unexpectedError("n/a");
    return <ErrorState detail={detail} onRetry={() => calibration.refetch()} />;
  }

  if (!calibration.data || calibration.data.windows.length === 0) {
    return <EmptyState message="No resolved forecasts yet, so there is no calibration to report." />;
  }

  return (
    <div>
      <h1 style={{ fontSize: "var(--fs-xl)" }}>Calibration</h1>
      <p className="muted">
        {withSampleSize("resolved forecasts", calibration.data.resolved_forecasts)}
      </p>

      <label style={{ display: "block", marginBottom: "var(--s-3)" }}>
        <span className="muted">Horizon</span>{" "}
        <select
          value={horizon}
          onChange={(e) => setHorizon(e.target.value === "all" ? "all" : Number(e.target.value))}
        >
          <option value="all">All</option>
          {horizons.map((h) => (
            <option key={h} value={h}>
              {h}d
            </option>
          ))}
        </select>
      </label>

      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Model</th>
              <th scope="col">Horizon</th>
              <th scope="col">Window</th>
              <th scope="col" className="numeric">
                n
              </th>
              <th scope="col" className="numeric">
                Coverage 50%
              </th>
              <th scope="col" className="numeric">
                Coverage 80%
              </th>
              <th scope="col" className="numeric">
                Coverage 90%
              </th>
              <th scope="col" className="numeric">
                Mean CRPS
              </th>
              <th scope="col" className="numeric">
                Mean Brier
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((w) => (
              <tr key={`${w.model}-${w.horizon}-${w.window}`}>
                <td>{w.model}</td>
                <td className="numeric">{w.horizon}d</td>
                <td>{windowLabel(w.window)}</td>
                <td className="numeric">{w.n}</td>
                <td className="numeric">{w.n < MIN_SAMPLE ? copy.sampleTooSmall : `${(w.coverage_50 * 100).toFixed(0)}%`}</td>
                <td className="numeric">{w.n < MIN_SAMPLE ? copy.sampleTooSmall : `${(w.coverage_80 * 100).toFixed(0)}%`}</td>
                <td className="numeric">{w.n < MIN_SAMPLE ? copy.sampleTooSmall : `${(w.coverage_90 * 100).toFixed(0)}%`}</td>
                <td className="numeric">{w.n < MIN_SAMPLE ? copy.sampleTooSmall : w.mean_crps.toFixed(4)}</td>
                <td className="numeric">{w.n < MIN_SAMPLE ? copy.sampleTooSmall : w.mean_brier.toFixed(4)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <section style={{ marginTop: "var(--s-6)" }}>
        <h2 style={{ fontSize: "var(--fs-lg)" }}>Reliability diagram</h2>
        <p className="muted" title={copy.notComputedYet}>
          {"—"} the API does not return per-bucket reliability data yet, only the headline
          coverage figures in the table above.
        </p>
      </section>

      <section style={{ marginTop: "var(--s-5)" }}>
        <h2 style={{ fontSize: "var(--fs-lg)" }}>Breakdown by regime and evidence source</h2>
        <p className="muted" title={copy.notComputedYet}>
          {"—"} not exposed by `GET /v1/calibration` yet.
        </p>
      </section>
    </div>
  );
}
