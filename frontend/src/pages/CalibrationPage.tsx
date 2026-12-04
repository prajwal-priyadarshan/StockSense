import { useMemo, useState } from "react";
import { useCalibration } from "../queries/useCalibration";
import { useReliability } from "../queries/useReliability";
import { useTrackRecord } from "../queries/useTrackRecord";
import { ReliabilityDiagram, TrustChart } from "../components/data/TrackRecordCharts";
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
 * The track record: the belief against other models on identical forecasts, each model's coverage,
 * the stated chances against what happened, and the trust each evidence source has earned.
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

  const comparisons = useMemo(() => {
    const all = calibration.data?.comparisons ?? [];
    return horizon === "all" ? all : all.filter((c) => c.horizon === horizon);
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
      <div className="page-head">
        <h1 className="page-title">Track record</h1>
        <span className="stat">{withSampleSize("resolved forecasts", calibration.data.resolved_forecasts)}</span>
      </div>

      <div className="toolbar">
        <label className="inline-field">
          <span className="muted">Horizon</span>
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
      </div>

      {comparisons.length > 0 && (
        <section className="block">
          <h2 className="section-title">Do the beliefs beat the plain model?</h2>
          <p className="muted">
            Only forecasts both made for the same stock and date. Brier score: lower is better, so a negative
            difference favours the belief.
          </p>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">Against</th>
                  <th scope="col">Horizon</th>
                  <th scope="col">Window</th>
                  <th scope="col" className="numeric">n</th>
                  <th scope="col" className="numeric">Belief</th>
                  <th scope="col" className="numeric">Model</th>
                  <th scope="col" className="numeric">Difference</th>
                  <th scope="col" className="numeric">Days belief better</th>
                </tr>
              </thead>
              <tbody>
                {comparisons.map((c) => (
                  <tr key={`${c.baseline}-${c.horizon}-${c.window}`}>
                    <td>{c.baseline}</td>
                    <td className="numeric">{c.horizon}d</td>
                    <td>{windowLabel(c.window)}</td>
                    <td className="numeric">{c.n}</td>
                    <td className="numeric">{c.belief_brier.toFixed(4)}</td>
                    <td className="numeric">{c.baseline_brier.toFixed(4)}</td>
                    <td className={`numeric ${c.difference < 0 ? "up" : c.difference > 0 ? "down" : ""}`}>
                      {`${c.difference > 0 ? "+" : ""}${c.difference.toFixed(4)}`}
                    </td>
                    <td className="numeric">{`${c.sessions_better} of ${c.sessions}`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <h2 className="section-title">Each model over its own history</h2>
      <p className="muted">
        The models started on different dates, so do not compare scores between rows here.
      </p>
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

      <TrackRecordSection horizon={horizon === "all" ? 1 : horizon} />

      <ReliabilitySection />
    </div>
  );
}

/** The stated chances against what happened, and how each source's trust has moved. */
function TrackRecordSection({ horizon }: { horizon: number }) {
  const record = useTrackRecord();
  if (record.isLoading) return <LoadingBlock height={200} label="Loading the track record" />;
  if (record.isError || !record.data) {
    const detail = record.error instanceof ApiError ? record.error.detail : copy.unexpectedError("n/a");
    return <ErrorState detail={detail} onRetry={() => record.refetch()} />;
  }
  return (
    <>
      <section className="block">
        <h2 className="section-title">Said against happened, {horizon === 1 ? "1 session" : `${horizon} sessions`} ahead</h2>
        <p className="muted">
          On the dashed line, a stated chance matches how often it happened. Points need at least {MIN_SAMPLE} cases.
        </p>
        <ReliabilityDiagram bins={record.data.bins ?? []} horizon={horizon} minimum={MIN_SAMPLE} />
      </section>
      <section className="block">
        <h2 className="section-title">Trust earned over time</h2>
        <p className="muted">1.0 takes a source at its word; lower counts its evidence for less.</p>
        <TrustChart trust={record.data.trust ?? []} />
      </section>
    </>
  );
}

/** How much each evidence source is trusted, by horizon, with the resolved sample behind each
 * weight (E-34). The weights are not yet conditioned on market regime, so there is no regime
 * breakdown to show. */
function ReliabilitySection() {
  const reliability = useReliability();
  const data = reliability.data;
  return (
    <section className="block">
      <h2 className="section-title">Evidence source reliability</h2>
      {reliability.isLoading && <LoadingBlock height={80} label="Loading reliability" />}
      {reliability.isError && (
        <ErrorState
          detail={reliability.error instanceof ApiError ? reliability.error.detail : copy.unexpectedError("n/a")}
          onRetry={() => reliability.refetch()}
        />
      )}
      {data && data.sources.length === 0 && (
        <p className="muted">No weights fitted yet. They arrive once enough forecasts have resolved.</p>
      )}
      {data && data.sources.length > 0 && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Source</th>
                <th scope="col" className="numeric">Horizon (sessions)</th>
                <th scope="col" className="numeric">Weight</th>
                <th scope="col" className="numeric">Resolved beliefs</th>
              </tr>
            </thead>
            <tbody>
              {data.sources.map((r) => (
                <tr key={`${r.source}-${r.horizon}`}>
                  <td>{r.source}</td>
                  <td className="numeric">{r.horizon}</td>
                  <td className="numeric">{r.weight.toFixed(2)}</td>
                  <td className="numeric">
                    {r.n_resolved < MIN_SAMPLE ? copy.sampleTooSmall : r.n_resolved.toLocaleString("en-IN")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted note">
            Tempering by horizon:{" "}
            {data.tempering.map((t) => `${t.horizon} sessions ${t.tau.toFixed(2)}`).join(", ")}. A value near
            0 means the evidence adds little over the model alone. Weights are not split by market regime; evidence that has failed in the current regime is cut by the Skeptic.
          </p>
        </div>
      )}
    </section>
  );
}
