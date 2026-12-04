import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useStockPage, useStockEvidence } from "../queries/useStockPage";
import { LoadingBlock } from "../components/state/LoadingBlock";
import { ErrorState } from "../components/state/ErrorState";
import { EmptyState } from "../components/state/EmptyState";
import { ScenarioBar } from "../components/data/ScenarioBar";
import { PriceChart } from "../components/data/PriceChart";
import { AgentPanel } from "../components/agents/AgentPanel";
import { useStockAgents } from "../queries/useAgents";
import { formatChange, formatDateIst, formatPrice, formatTimestampIst, MISSING, plainWords } from "../lib/format";
import { ApiError } from "../lib/apiClient";
import { copy } from "../copy";
import type { Belief, Forecast } from "../types/api";

const HORIZON_LABELS: Record<number, string> = { 0: "Nowcast", 1: "1 day", 5: "5 days", 20: "20 days" };

function quantileRangeForHorizon(forecasts: Forecast[], horizon: number): { low: number; high: number } | null {
  // "belief_v1" is the product's own model; §6.4 wants the 80% range this belief implies, not a
  // benchmark model's, so a benchmark forecast at the same horizon (e.g. "ewma_normal") is
  // skipped even if belief_v1's forecast for that horizon is missing.
  const forecast = forecasts.find((f) => f.horizon === horizon && f.model === "belief_v1");
  if (!forecast) return null;
  const low = forecast.price_quantiles["0.1"];
  const high = forecast.price_quantiles["0.9"];
  if (low === undefined || high === undefined || !forecast.issue_close) return null;
  return {
    low: ((low - forecast.issue_close) / forecast.issue_close) * 100,
    high: ((high - forecast.issue_close) / forecast.issue_close) * 100,
  };
}

function BeliefRow({ belief, forecasts }: { belief: Belief; forecasts: Forecast[] }) {
  const [expanded, setExpanded] = useState(false);
  const range = quantileRangeForHorizon(forecasts, belief.horizon);
  const forecast = forecasts.find((f) => f.horizon === belief.horizon && f.model === "belief_v1");
  const label = HORIZON_LABELS[belief.horizon] ?? `${belief.horizon}d`;

  return (
    <tr>
      <td>{label}</td>
      <td>
        <ScenarioBar probs={belief.probabilities} />
      </td>
      <td className="numeric">
        {range
          ? `${range.low >= 0 ? "+" : "−"}${Math.abs(range.low).toFixed(1)}% … ${
              range.high >= 0 ? "+" : "−"
            }${Math.abs(range.high).toFixed(1)}%`
          : MISSING}
      </td>
      <td>
        {belief.no_edge ? (
          <div>
            <strong>{copy.noEdgeShort}</strong>
            {belief.no_edge_reasons.length > 0 && (
              <ul style={{ margin: "var(--s-1) 0 0", paddingLeft: "var(--s-4)" }}>
                {belief.no_edge_reasons.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
            )}
          </div>
        ) : (
          ""
        )}
      </td>
      <td>
        <button
          type="button"
          disabled={!forecast}
          onClick={() => setExpanded((e) => !e)}
          className="btn-link"
        >
          {forecast ? (expanded ? "Hide quantiles" : "Show quantiles") : MISSING}
        </button>
        {expanded && forecast && (
          <table style={{ marginTop: "var(--s-2)" }}>
            <thead>
              <tr>
                <th scope="col">Quantile</th>
                <th scope="col" className="numeric">
                  Price
                </th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(forecast.price_quantiles)
                .sort((a, b) => Number(a[0]) - Number(b[0]))
                .map(([level, price]) => (
                  <tr key={level}>
                    <td>q{(Number(level) * 100).toFixed(0).padStart(2, "0")}</td>
                    <td className="numeric">{formatPrice(price)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        )}
      </td>
    </tr>
  );
}

export function StockPage() {
  const { symbol = "" } = useParams<{ symbol: string }>();
  const stock = useStockPage(symbol);
  const evidence = useStockEvidence(symbol);
  const agents = useStockAgents(symbol);

  const sortedBeliefs = useMemo(
    () => [...(stock.data?.beliefs ?? [])].sort((a, b) => a.horizon - b.horizon),
    [stock.data],
  );

  if (stock.isLoading) return <LoadingBlock height={480} label={`Loading ${symbol}`} />;

  if (stock.isError) {
    const detail = stock.error instanceof ApiError ? stock.error.detail : copy.unexpectedError("n/a");
    return <ErrorState detail={detail} onRetry={() => stock.refetch()} />;
  }

  if (!stock.data) return <EmptyState message={copy.crossTenant404} />;

  const { quote } = stock.data;

  return (
    <div>
      <header className="stock-head">
        <Link to="/dashboard" className="muted back">
          ← Dashboard
        </Link>
        <div className="stock-title">
          <h1 className="page-title">{stock.data.symbol}</h1>
          <span className="numeric stock-price">{formatPrice(quote.ltp)}</span>
          <span className={`numeric pill ${quote.change >= 0 ? "up" : "down"}`}>
            {formatChange(quote.change, quote.change_pct)}
          </span>
          {quote.price_source === "close" && (
            <span className="muted">
              last close{quote.price_as_of ? `, ${formatDateIst(quote.price_as_of)}` : ""}
            </span>
          )}
        </div>
      </header>

      <section className="block">
        <h2 className="section-title">Price and expected range</h2>
        <PriceChart closes={stock.data.daily_closes ?? []} forecasts={stock.data.forecasts} />
      </section>

      <section className="block">
        <h2 className="section-title">Belief</h2>
        {sortedBeliefs.length === 0 ? (
          <EmptyState message={copy.beliefsNotAvailable} />
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">Horizon</th>
                  <th scope="col">Scenarios</th>
                  <th scope="col" className="numeric">
                    80% range
                  </th>
                  <th scope="col">Status</th>
                  <th scope="col">Quantiles</th>
                </tr>
              </thead>
              <tbody>
                {sortedBeliefs.map((b) => (
                  <BeliefRow key={b.horizon} belief={b} forecasts={stock.data!.forecasts} />
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Link to={`/stocks/${stock.data.symbol}/analysis`} className="btn-cta analysis-link">
          Run deep analysis
        </Link>
      </section>

      <section className="block">
        <h2 className="section-title">Agents</h2>
        {agents.isLoading && <LoadingBlock height={160} label="Loading agents" />}
        {agents.isError && (
          <ErrorState
            detail={agents.error instanceof ApiError ? agents.error.detail : copy.unexpectedError("n/a")}
            onRetry={() => agents.refetch()}
          />
        )}
        {agents.data && <AgentPanel reports={agents.data} />}
      </section>

      <section className="block">
        <h2 className="section-title">Evidence</h2>
        {evidence.isLoading && <LoadingBlock height={160} label="Loading evidence" />}
        {evidence.isError && (
          <ErrorState
            detail={evidence.error instanceof ApiError ? evidence.error.detail : copy.unexpectedError("n/a")}
            onRetry={() => evidence.refetch()}
          />
        )}
        {evidence.data && evidence.data.length === 0 && <EmptyState message="No evidence recorded in this window." />}
        {evidence.data && evidence.data.length > 0 && (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">Date</th>
                  <th scope="col">Time</th>
                  <th scope="col">Source</th>
                  <th scope="col">Claim</th>
                  <th scope="col">Strength</th>
                  <th scope="col" className="numeric">
                    Half-life (sessions)
                  </th>
                  <th scope="col" className="numeric">
                    Past cases
                  </th>
                </tr>
              </thead>
              <tbody>
                {evidence.data.map((e, i) => {
                  const [type, strength] = e.evidence_key.includes(":")
                    ? e.evidence_key.split(":")
                    : [e.evidence_key, MISSING];
                  const claim = e.label?.replace(/ \((weak|strong)\)$/, "") || plainWords(type);
                  return (
                    // The API gives no evidence id, and the intraday producer repeats one claim many times in
                    // a session with the same date and cluster, so the position is part of the key. The
                    // list is read-only and never reordered, so an index key is safe here.
                    <tr key={`${e.evidence_key}-${e.valid_date}-${e.cluster_id}-${i}`}>
                      <td>{formatDateIst(e.valid_date)}</td>
                      <td className="numeric">{formatTimestampIst(e.known_time)}</td>
                      <td>{e.source}</td>
                      <td>{claim}</td>
                      <td>{strength}</td>
                      <td className="numeric">{e.half_life_sessions.toFixed(1)}</td>
                      <td className="numeric">
                        {e.n_obs == null ? copy.sampleTooSmall : e.n_obs.toLocaleString("en-IN")}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="block">
        <h2 className="section-title">Challenges</h2>
        {sortedBeliefs.every((b) => b.challenges.length === 0) ? (
          <p className="muted">No active challenges.</p>
        ) : (
          <ul className="card plain-list">
            {sortedBeliefs.flatMap((b) =>
              b.challenges.map((c) => (
                <li key={`${b.horizon}-${c}`}>
                  <span className="muted">{HORIZON_LABELS[b.horizon] ?? `${b.horizon}d`}:</span> {c}
                </li>
              )),
            )}
          </ul>
        )}
      </section>

      <p className="muted">
        <Link to="/calibration">How far the beliefs and each source have earned trust</Link>
      </p>
    </div>
  );
}
