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
  /** "live" for the feed's last trade, "close" for the latest daily close. */
  price_source?: "live" | "close" | string;
  price_as_of?: string | null;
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

export interface DailyClose {
  day: string;
  close: number;
}

export interface Evidence {
  evidence_key: string;
  /** The key in words. */
  label?: string;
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
  /** Largest move of any scenario away from its base rate (0 = nothing unusual). */
  shift?: number;
}

export interface ScreenerResponse {
  horizon: number;
  rerate: ScreenerItem[];
  derate: ScreenerItem[];
  /** How many beliefs at this horizon are no edge. */
  no_edge: number;
  /** Every symbol with a belief at this horizon, no-edge included, largest shift first. */
  items?: ScreenerItem[];
}

export interface StockPageResponse {
  symbol: string;
  quote: Quote;
  bars_1m: Bar[];
  /** Oldest first, about six months. */
  daily_closes?: DailyClose[];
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

/** The belief against another model on identical forecasts; a negative difference favours it. */
export interface CalibrationComparison {
  baseline: string;
  horizon: number;
  window: number;
  n: number;
  sessions: number;
  belief_brier: number;
  baseline_brier: number;
  difference: number;
  sessions_better: number;
}

export interface CalibrationResponse {
  resolved_forecasts: number;
  comparisons?: CalibrationComparison[];
  windows: CalibrationWindow[];
}

export interface WatchlistResponse {
  symbols: string[];
}

export interface SystemStatusResponse {
  feed_status: string;
  market_session: string;
  source_health: Record<string, string>;
  /** The market's regime from the latest live daily run, or null before the first one. */
  regime?: { label: string; probability: number; as_of: string; annualised_vol: number } | null;
  /** How old the daily data is and when the daily run last completed; null if unreadable. */
  data?: {
    latest_session: string | null;
    sessions_behind: number;
    stale: boolean;
    last_run_date?: string | null;
    last_run_finished_at?: string | null;
  } | null;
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

// ---- agents.py ------------------------------------------------------------------------------

export interface SourceRef {
  kind: string;
  ref_id: string;
  value: string;
  url?: string | null;
}

export interface AgentEvidence {
  evidence_key: string;
  description: string;
  direction: number;
  strength: string;
  half_life_sessions: number;
  day: string;
  age_sessions: number;
  sources: SourceRef[];
}

/** One analyst's latest view of one stock. */
export interface AgentReport {
  agent: string;
  status: "ok" | "no_data" | "failed" | string;
  stance: "positive" | "neutral" | "negative" | string;
  summary: string;
  as_of: string;
  /** False while its evidence is shown as context and does not move beliefs. */
  scored?: boolean;
  evidence: AgentEvidence[];
  metrics: Record<string, number>;
  data_through?: string | null;
}

export interface AgentStance {
  symbol: string;
  agent: string;
  as_of: string;
  status: string;
  stance: string;
}

export interface Disagreement {
  symbol: string;
  as_of: string;
  positive: string[];
  negative: string[];
}

export interface SkepticChallenge {
  check: string;
  severity: string;
  rationale: string;
}

export interface AnalysisReport {
  workflow_id: string;
  narrative: string | null;
  answer_source: string;
  stages: string[];
  reasons?: string[];
  facts?: string[];
  agents: AgentReport[];
  challenges: SkepticChallenge[];
  partial: boolean;
}

// ---- chat.py --------------------------------------------------------------------------------

export interface ChatSessionCreated {
  session_id: string;
}

/** SSE event payloads from POST /v1/chat/sessions/{id}/messages. */
export type ChatSseEvent =
  | { event: "route"; data: { intent: string; symbol: string | null; horizon: number | null } }
  | { event: "token"; data: { text: string } }
  | { event: "done"; data: { source: string; reasons: string[]; facts: string[]; analysis?: StartedAnalysis | null } };

export interface StartedAnalysis {
  workflow_id: string;
  symbol: string;
  horizon: number;
}

export interface ApiErrorBody {
  detail: string;
}
