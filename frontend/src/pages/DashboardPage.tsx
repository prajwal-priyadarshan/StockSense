import { useMemo, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useScreener } from "../queries/useScreener";
import { useDashboardQuotes } from "../queries/useDashboard";
import { useLiveQuotes } from "../api/useLiveQuotes";
import { LoadingBlock } from "../components/state/LoadingBlock";
import { ErrorState } from "../components/state/ErrorState";
import { EmptyState } from "../components/state/EmptyState";
import { ScenarioBar } from "../components/data/ScenarioBar";
import { RegimeChip } from "../components/data/RegimeChip";
import { formatChange, formatPrice, MISSING } from "../lib/format";
import { ApiError } from "../lib/apiClient";
import { copy } from "../copy";
import type { ScreenerItem } from "../types/api";

// Sessions. 1d first: it is the horizon where the model's evidence has out-of-sample value, so the
// longer ones are often all "no edge" (a fitted tempering tau of 0).
const HORIZONS = [1, 5, 20] as const;
type Horizon = (typeof HORIZONS)[number];
const DEFAULT_HORIZON: Horizon = 1;

type SortKey = "symbol" | "score";
type SortDir = "asc" | "desc";

interface Row extends ScreenerItem {
  side: "rerate" | "derate";
}

/**
 * UI-SPEC §6.3 Dashboard. The table's data source is GET /v1/screener, not GET /v1/dashboard:
 * `/v1/dashboard` only returns the user's watchlist (3 symbols in this workspace today -
 * `WatchlistRepository.current`), while `/v1/screener` covers every symbol the belief engine has
 * scored - the Nifty 50 universe (ADR-0009) - which is the whole point of this page per the
 * brief: show the real universe, not the cut-down dev tool's handful of symbols.
 *
 * Known, honest gaps versus the spec's column list, all backed by reading the actual response
 * models rather than guessing (see src/types/api.ts's header comment):
 *  - `ScreenerItem` has no company name, LTP, change or timestamp - the gateway doesn't return
 *    them on this endpoint. Last/Change is filled in from GET /v1/dashboard's quotes where the
 *    symbol happens to be on the watchlist too (both are real API data, merged, not invented);
 *    everywhere else it is the missing-value dash per §10.
 *  - Regime has no backend field anywhere yet (checked every schema in api_models.py) - always
 *    "not computed yet".
 *  - The 80% range needs per-symbol forecast quantiles (`GET /v1/stocks/{symbol}`); fetching that
 *    for 50 rows on every poll is not a reasonable trade for this page, so it reads "—" here and
 *    is shown in full on the stock page.
 *  - `no_edge` is returned only as a count, not as a symbol list (`screener.py`), so those
 *    symbols cannot be listed individually; the count is surfaced as its own line instead of
 *    being silently dropped (§1.4 "no edge is a first-class state").
 */
export function DashboardPage() {
  const [horizon, setHorizon] = useState<Horizon>(DEFAULT_HORIZON);
  const screener = useScreener(horizon);
  const dashboard = useDashboardQuotes();
  const quotes = dashboard.data?.quotes;
  const watchedSymbols = useMemo(() => (quotes ?? []).map((q) => q.symbol), [quotes]);
  // The live feed opens only after the first snapshot (UI-SPEC §9) and then patches the cache.
  useLiveQuotes(watchedSymbols, dashboard.data !== undefined);
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("symbol");
  const [sortDir, setSortDir] = useState<SortDir>("asc");

  const priceBySymbol = useMemo(() => {
    const map = new Map<string, { ltp: number; change: number; change_pct: number }>();
    for (const q of dashboard.data?.quotes ?? []) {
      map.set(q.symbol, { ltp: q.ltp, change: q.change, change_pct: q.change_pct });
    }
    return map;
  }, [dashboard.data]);

  const rows: Row[] = useMemo(() => {
    if (!screener.data) return [];
    const rerate: Row[] = screener.data.rerate.map((r) => ({ ...r, side: "rerate" }));
    const derate: Row[] = screener.data.derate.map((r) => ({ ...r, side: "derate" }));
    return [...rerate, ...derate];
  }, [screener.data]);

  const visibleRows = useMemo(() => {
    const filtered = search.trim()
      ? rows.filter((r) => r.symbol.toLowerCase().includes(search.trim().toLowerCase()))
      : rows;
    const sorted = [...filtered].sort((a, b) => {
      if (sortKey === "symbol") return a.symbol.localeCompare(b.symbol);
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
    <div role="group" aria-label="Horizon" style={{ display: "flex", gap: "var(--s-2)" }}>
      {HORIZONS.map((h) => (
        <button
          key={h}
          type="button"
          aria-pressed={h === horizon}
          onClick={() => setHorizon(h)}
          style={{ fontWeight: h === horizon ? 600 : 400 }}
        >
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
        <div style={{ display: "flex", alignItems: "baseline", gap: "var(--s-4)", marginBottom: "var(--s-3)" }}>
          <h1 style={{ fontSize: "var(--fs-xl)", margin: 0 }}>Dashboard</h1>
          {switcher}
        </div>
        {body}
      </div>
    );
  }

  return (
    <div>
      <div style={{ display: "flex", alignItems: "baseline", gap: "var(--s-4)", marginBottom: "var(--s-3)" }}>
        <h1 style={{ fontSize: "var(--fs-xl)", margin: 0 }}>Dashboard</h1>
        {switcher}
        <span className="muted" style={{ fontSize: "var(--fs-sm)" }}>
          {rows.length} {rows.length === 1 ? "symbol" : "symbols"} with an edge at {horizon}d
          {screener.data && screener.data.no_edge > 0 && (
            <> &middot; {screener.data.no_edge} more symbols: {copy.noEdgeShort} (not individually listed)</>
          )}
        </span>
      </div>
      <input
        type="search"
        placeholder="Search symbol (/)"
        aria-label="Search symbol"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        style={{
          marginBottom: "var(--s-3)",
          padding: "var(--s-2)",
          border: "var(--border-w) solid var(--border-strong)",
          borderRadius: "var(--radius)",
          background: "var(--bg)",
          color: "var(--text)",
          width: 240,
        }}
      />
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
              <th scope="col">Regime</th>
              <th scope="col">{`${horizon}d view`}</th>
              <th scope="col">80% range</th>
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
                  <td>{row.symbol}</td>
                  <td className="numeric">{price ? formatPrice(price.ltp) : MISSING}</td>
                  <td className={`numeric ${price ? (price.change >= 0 ? "up" : "down") : ""}`}>
                    {price ? formatChange(price.change, price.change_pct) : MISSING}
                  </td>
                  <td>
                    <RegimeChip value={null} />
                  </td>
                  <td>
                    <ScenarioBar probs={row.probabilities} />
                  </td>
                  <td className="numeric faint">{MISSING}</td>
                  <td>{row.no_edge ? copy.noEdgeShort : ""}</td>
                  <td className="numeric">{row.score.toFixed(3)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {visibleRows.length === 0 && <EmptyState message={`No symbol matches "${search}".`} />}
    </div>
  );
}
