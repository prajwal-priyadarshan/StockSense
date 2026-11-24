/**
 * Types for the gateway's actual `/v1` responses.
 *
 * Hand-written against the real Pydantic models in
 * `services/gateway/src/stocksense_gateway/routers/*.py` and
 * `packages/schemas/src/stocksense_schemas/api_models.py` (read 2026-10-13) rather than invented
 * or generated from a spec document, per UI-SPEC §3 "hand-written API types drift" and §1.9 "the
 * UI never computes" - if a field isn't here, the backend does not return it yet, and the UI must
 * show that honestly ("not computed yet") rather than inventing it.
 */

// ---- auth.py ----------------------------------------------------------------------------------

export interface LoginRequest {
  password: string;
}

export interface LoginResponse {
  token: string;
}

// ---- api_models.py -----------------------------------------------------------------------------

export interface BeliefSummary {
  horizon: number;
  rerate: number;
  range: number;
  derate: number;
  no_edge: boolean;
}

export interface Quote {
  symbol: string;
  ltp: number;
  change: number;
  change_pct: number;
  volume: number;
  realized_vol: number | null;
  volume_z_score: number | null;
  belief: BeliefSummary | null;
}

export interface Bar {
  bar_start: string;
  bar_end: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  vwap: number | null;
  is_final: boolean;
}

export interface DashboardResponse {
  market_status: string;
  quotes: Quote[];
  seq: number;
}

export interface Forecast {
  forecast_id: string;
  model: string;
  horizon: number;
  issue_date: string;
  maturity_date: string;
  issue_close: number;
  /** log-return quantile levels as string keys, e.g. "0.05", "0.5", "0.95" */
  price_quantiles: Record<string, number>;
  scenario_probs: ScenarioProbs;
}

/** The three-way scenario split. Keys as the belief/forecast engine emits them. */
export interface ScenarioProbs {
  rerate: number;
  range: number;
  derate: number;
}

export interface Belief {
  horizon: number;
  issue_date: string;
  probabilities: ScenarioProbs;
  total_weight: number;
  no_edge: boolean;
  no_edge_reasons: string[];
  top_evidence: [string, number][];
  challenges: string[];
}

export interface Evidence {
  evidence_key: string;
  source: string;
  cluster_id: string;
  valid_date: string;
  half_life_sessions: number;
  /** When the evidence became known; tells apart a claim the intraday producer repeats in a session. */
  known_time?: string | null;
  /** Past cases behind this evidence's likelihood ratio (5 sessions); null means too few to use. */
  n_obs?: number | null;
}

export interface ScreenerItem {
  symbol: string;
  horizon: number;
  score: number;
  probabilities: ScenarioProbs;
  no_edge: boolean;
  reasons: string[];
}

export interface ScreenerResponse {
  horizon: number;
  rerate: ScreenerItem[];
  derate: ScreenerItem[];
  /** Count only - the backend does not return which symbols these are (screener.py §PHASE-04). */
  no_edge: number;
}

export interface StockPageResponse {
  symbol: string;
  quote: Quote;
  bars_1m: Bar[];
  forecasts: Forecast[];
  beliefs: Belief[];
}

export interface CalibrationWindow {
  model: string;
  horizon: number;
  /** trading sessions; a value >= the ledger size means all history */
  window: number;
  n: number;
  coverage_50: number;
  coverage_80: number;
  coverage_90: number;
  mean_crps: number;
  mean_brier: number;
}

export interface CalibrationResponse {
  resolved_forecasts: number;
  windows: CalibrationWindow[];
}

export interface WatchlistResponse {
  symbols: string[];
}

export interface SystemStatusResponse {
  feed_status: string;
  market_session: string;
  source_health: Record<string, string>;
  trading_mode?: "paper" | "live" | string;
}

// ---- alerts.py ----------------------------------------------------------------------------------

export interface AlertItem {
  alert_id: string;
  rule_id: string;
  subject: string;
  severity: string;
  value: number;
  fired_at: string;
  causes: unknown;
  acknowledged: boolean;
}

// ---- trading.py -----------------------------------------------------------------------------

export interface Proposal {
  proposal_id: string;
  symbol: string;
  side: string;
  horizon: number;
  quantity: number;
  limit_price: number;
  notional: number;
  state: string;
  policy_version: string;
  rationale: Record<string, unknown>;
  risk_results: unknown;
  proposal_sanity: { check: string; action: string; factor: number }[];
  expires_at: string;
  decided_by: string | null;
}

export interface OrderSummary {
  client_order_id: string;
  proposal_id: string;
  symbol: string;
  side: string;
  quantity: number;
  state: string;
  filled_quantity: number;
  average_price: number | null;
}

export interface KillSwitchState {
  active: boolean;
  reason?: string;
  by?: string;
  at?: string;
}

// ---- chat.py --------------------------------------------------------------------------------

export interface ChatSessionCreated {
  session_id: string;
}

/** SSE event payloads from POST /v1/chat/sessions/{id}/messages. */
export type ChatSseEvent =
  | { event: "route"; data: { intent: string; symbol: string | null; horizon: number | null } }
  | { event: "token"; data: { text: string } }
  | { event: "done"; data: { source: string; reasons: string[]; facts: string[] } };

export interface ApiErrorBody {
  detail: string;
}
