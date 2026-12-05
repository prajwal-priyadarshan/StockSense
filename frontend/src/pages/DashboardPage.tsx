import { useMemo, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useScreener } from "../queries/useScreener";
import { useDashboardQuotes } from "../queries/useDashboard";
import { useLiveQuotes } from "../api/useLiveQuotes";
import { DEMO_MODE } from "../lib/demoMode";
import { LoadingBlock } from "../components/state/LoadingBlock";
import { ErrorState } from "../components/state/ErrorState";
import { EmptyState } from "../components/state/EmptyState";
import { ScenarioBar } from "../components/data/ScenarioBar";
import { AgentDots } from "../components/agents/AgentDots";
import { DisagreementList } from "../components/agents/DisagreementList";
import { useAgentStances } from "../queries/useAgents";
import { formatChange, formatPrice, MISSING } from "../lib/format";
import { ApiError } from "../lib/apiClient";
import { copy } from "../copy";
import type { ScreenerItem } from "../types/api";

// Sessions. 1d first: it is the horizon where the model's evidence has out-of-sample value, so the
// longer ones are often all "no edge" (a fitted tempering tau of 0).
const HORIZONS = [1, 5, 20] as const;
type Horizon = (typeof HORIZONS)[number];
const DEFAULT_HORIZON: Horizon = 1;

type SortKey = "symbol" | "score" | "shift";
type SortDir = "asc" | "desc";

type Row = ScreenerItem;

/**
 * UI-SPEC §6.3 Dashboard. Rows come from GET /v1/screener's `items`: every symbol in the universe
 * with a belief at the chosen horizon, no-edge ones included, so the table is never empty while
 * beliefs exist. "Move" is how far the belief moved from the horizon's base rate, which is the
 * honest measure of "something unusual here"; the default order puts the largest moves first.
 * Last and Change come from GET /v1/dashboard?scope=universe: the live price when the feed has
 * one, otherwise the latest daily close, each against the previous session's close.
 */
export function DashboardPage() {
  const [horizon, setHorizon] = useState<Horizon>(DEFAULT_HORIZON);
  const screener = useScreener(horizon);
  const dashboard = useDashboardQuotes(horizon);
  const stances = useAgentStances();
  const stancesBySymbol = useMemo(() => {
    const map = new Map<string, NonNullable<typeof stances.data>>();
    const list = Array.isArray(stances.data) ? stances.data : [];
    for (const s of list) map.set(s.symbol, [...(map.get(s.symbol) ?? []), s]);
    return map;
  }, [stances.data]);
  const quotes = dashboard.data?.quotes;
  const watchedSymbols = useMemo(() => (quotes ?? []).map((q) => q.symbol), [quotes]);
  // The live feed opens only after the first snapshot (UI-SPEC §9) and then patches the cache.
  useLiveQuotes(watchedSymbols, !DEMO_MODE && dashboard.data !== undefined);
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("shift");
  const [sortDir, setSortDir] = useState<SortDir>("desc");

  const priceBySymbol = useMemo(() => {
    const map = new Map<string, { ltp: number; change: number; change_pct: number; source?: string }>();
    for (const q of dashboard.data?.quotes ?? []) {
      map.set(q.symbol, { ltp: q.ltp, change: q.change, change_pct: q.change_pct, source: q.price_source });
    }
    return map;
  }, [dashboard.data]);

  const rows: Row[] = useMemo(() => {
    if (!screener.data) return [];
    // `items` lists every symbol; an older gateway only sends the two ranked lists.
    return screener.data.items ?? [...screener.data.rerate, ...screener.data.derate];
  }, [screener.data]);
  const withView = rows.filter((r) => !r.no_edge).length;

  const visibleRows = useMemo(() => {
    const filtered = search.trim()
      ? rows.filter((r) => r.symbol.toLowerCase().includes(search.trim().toLowerCase()))
      : rows;
    const sorted = [...filtered].sort((a, b) => {
      if (sortKey === "symbol") return a.symbol.localeCompare(b.symbol);
      if (sortKey === "shift") return (a.shift ?? 0) - (b.shift ?? 0) || b.symbol.localeCompare(a.symbol);
      return a.score - b.score;
    });
    if (sortDir === "desc") sorted.reverse();
    return sorted;
  }, [rows, search, sortKey, sortDir]);

  function toggleSort(key: SortKey) {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("asc");
    }
  }

  function renderSortableHeader(key: SortKey, label: string, numeric = false) {
    const active = sortKey === key;
    const ariaSort: "ascending" | "descending" | "none" = active
      ? sortDir === "asc"
        ? "ascending"
        : "descending"
      : "none";
    return (
      <th
        scope="col"
        aria-sort={ariaSort}
        className={numeric ? "numeric" : undefined}
        style={{ cursor: "pointer", userSelect: "none" }}
      >
        <button
          type="button"
          onClick={() => toggleSort(key)}
          style={{
            background: "none",
            border: "none",
            padding: 0,
            font: "inherit",
            color: "inherit",
            cursor: "pointer",
          }}
        >
          {label}
          {active ? (sortDir === "asc" ? " ↑" : " ↓") : ""}
        </button>
      </th>
    );
  }

  const switcher = (
    <div role="group" aria-label="Horizon" className="segmented">
      {HORIZONS.map((h) => (
        <button key={h} type="button" aria-pressed={h === horizon} onClick={() => setHorizon(h)}>
          {`${h}d`}
        </button>
      ))}
    </div>
  );

  if (screener.isLoading || screener.isError || rows.length === 0) {
    let body: ReactNode;
    if (screener.isLoading) {
      body = <LoadingBlock height={480} label="Loading screener" />;
    } else if (screener.isError) {
      const detail = screener.error instanceof ApiError ? screener.error.detail : copy.unexpectedError("n/a");
      body = <ErrorState detail={detail} onRetry={() => screener.refetch()} />;
    } else {
      // Beliefs that are all "no edge" are not the same as no beliefs: say which one this is.
      const noEdge = screener.data?.no_edge ?? 0;
      body = <EmptyState message={noEdge > 0 ? copy.screenerAllNoEdge(horizon, noEdge) : copy.screenerEmpty} />;
    }
    return (
      <div>
        <div className="page-head">
          <h1 className="page-title">Dashboard</h1>
          {switcher}
        </div>
        {body}
      </div>
    );
  }

  return (
    <div>
      <div className="page-head">
        <h1 className="page-title">Dashboard</h1>
        {switcher}
        <div className="stat-row">
          <span className="stat">
            {rows.length} {rows.length === 1 ? "symbol" : "symbols"} at {horizon}d
          </span>
          <span className={withView > 0 ? "stat stat--accent" : "stat"}>
            {withView} with an edge, {rows.length - withView} {copy.noEdgeShort}
          </span>
        </div>
      </div>
      {withView === 0 && <p className="muted">{copy.screenerAllNoEdge(horizon, rows.length)}</p>}
      <div className="toolbar">
        <input
          type="search"
          placeholder="Search symbol (/)"
          aria-label="Search symbol"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          style={{ width: 280 }}
        />
      </div>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              {renderSortableHeader("symbol", "Symbol")}
              <th className="numeric" scope="col">
                Last
              </th>
              <th className="numeric" scope="col">
                Change
              </th>
              <th scope="col">Agents</th>
              <th scope="col">{`${horizon}d view`}</th>
              {renderSortableHeader("shift", "Move", true)}
              <th scope="col">Status</th>
              {renderSortableHeader("score", "Score", true)}
            </tr>
          </thead>
          <tbody>
            {visibleRows.map((row) => {
              const price = priceBySymbol.get(row.symbol);
              return (
                <tr
                  key={row.symbol}
                  tabIndex={0}
                  onClick={() => navigate(`/stocks/${row.symbol}`)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") navigate(`/stocks/${row.symbol}`);
                  }}
                >
                  <td style={{ fontWeight: 500 }}>{row.symbol}</td>
                  <td className="numeric" title={price?.source === "close" ? "last close" : undefined}>
                    {price ? formatPrice(price.ltp) : MISSING}
                  </td>
                  <td className={`numeric ${price ? (price.change >= 0 ? "up" : "down") : ""}`}>
                    {price ? formatChange(price.change, price.change_pct) : MISSING}
                  </td>
                  <td>
                    <AgentDots stances={stancesBySymbol.get(row.symbol)} />
                  </td>
                  <td>
                    <ScenarioBar probs={row.probabilities} />
                  </td>
                  <td className="numeric">{row.shift === undefined ? MISSING : `${(row.shift * 100).toFixed(1)} pts`}</td>
                  <td title={row.no_edge ? row.reasons.join("; ") : undefined}>
                    {row.no_edge ? copy.noEdgeShort : "edge"}
                  </td>
                  <td className={`numeric ${row.score > 0 ? "up" : row.score < 0 ? "down" : ""}`}>{row.score.toFixed(3)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {visibleRows.length === 0 && <EmptyState message={`No symbol matches "${search}".`} />}
      <DisagreementList />
    </div>
  );
}
