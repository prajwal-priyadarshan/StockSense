# StockSense — Technical Requirements Document (TRD)

| Field | Value |
|---|---|
| Document | TRD |
| Status | Draft v1 |
| Related | `PRD.md`, `ARCHITECTURE.md`, `phases/*` |

This document is the technical contract. Where it conflicts with the architecture document, raise
an ADR and update both.

---

## 1. Scope

Covers the backend of StockSense: services, events, data model, APIs, algorithms, non-functional
requirements, testing, operations and security. The web client is covered only by the API
contract it consumes.

## 2. Technology stack

Versions are intentionally not pinned here. Pin them in Phase 00 after checking current releases
and record them in ADR-0002. **[VERIFY]** each tool's current version, maintenance status and
licence terms.

| Area | Choice | Notes |
|---|---|---|
| Language | Python 3.11+ | Type hints everywhere; strict mypy/pyright |
| Packaging | uv or Poetry workspaces **[DECISION]** | Monorepo with shared packages |
| API | FastAPI + Uvicorn | REST, SSE |
| WebSocket | FastAPI/Starlette WebSockets or dedicated ASGI app | Push gateway |
| Schemas | Pydantic v2 | Events, APIs, LLM structured outputs |
| Event bus | Redpanda (Kafka API) | Python client: confluent-kafka or aiokafka **[DECISION]** |
| Workflows | Temporal (Python SDK) **[VERIFY]** | Durable workflows, signals, timers |
| Relational DB | PostgreSQL | Ledger, projections, app data |
| Time series | TimescaleDB extension **[VERIFY]** licence | Hypertables, compression, continuous aggregates |
| Vectors | pgvector **[VERIFY]** host support | Semantic search over news/filings |
| Cache/pub-sub | Redis | Hot state, pub/sub, locks |
| Object store | MinIO (dev) / S3-compatible | Raw payloads, snapshots, artifacts |
| ML tracking | MLflow | Registry + experiments |
| Pipelines | Dagster | Training, backfills, evaluations |
| Quant libs | numpy, pandas/polars, statsmodels, arch, hmmlearn, scikit-learn, LightGBM, MAPIE, properscoring, PyMC (optional) **[VERIFY]** APIs | Deterministic models |
| LLM gateway | LiteLLM or custom thin gateway **[DECISION]** | Routing, budgets, caching |
| Agents | PydanticAI or plain Python tool-calling **[DECISION]** | Inside Temporal activities |
| LLM observability | Langfuse **[VERIFY]** | Traces, cost |
| Broker | Kite Connect Python SDK (REST + KiteTicker) **[VERIFY]** | Data + orders |
| NSE data | nselib / jugaad-data (unofficial) **[VERIFY]** terms | Flows, deals, ban lists |
| Observability | OpenTelemetry, Prometheus, Grafana, Loki (optional) | Traces, metrics, logs |
| Testing | pytest, hypothesis, testcontainers, locust/k6 | Unit → load |
| Containers | Docker, Docker Compose | Dev + initial prod |
| CI | GitHub Actions | Lint, type-check, tests, schema compatibility |

## 3. Non-functional requirements

| ID | Requirement | Target |
|---|---|---|
| NFR-1 | Tick-to-screen latency (p95, market hours) | ≤ 1 s **[TARGET]** |
| NFR-2 | Event-to-belief latency for news/filings (p95) | ≤ 10 s **[TARGET]** |
| NFR-3 | Dashboard snapshot API latency (p95) | ≤ 300 ms **[TARGET]** |
| NFR-4 | Chat first token latency (p95) | ≤ 3 s **[TARGET]** |
| NFR-5 | Market-hours data availability | ≥ 99% of minutes **[TARGET]** |
| NFR-6 | Replay determinism | 100% identical outputs in deterministic mode |
| NFR-7 | Replay speed | ≥ 10× real time for EOD-granularity replays **[TARGET]** |
| NFR-8 | Durability | No committed event lost; ledger is source of truth |
| NFR-9 | Idempotency | Every consumer tolerant of duplicate delivery |
| NFR-10 | Recoverability | Belief engine rebuild from ledger within minutes for T1/T2 **[TARGET]** |
| NFR-11 | Cost | LLM daily spend ≤ configured budget; hard stop enforced |
| NFR-12 | Security | No secrets in repo; encrypted broker tokens and portfolio data |
| NFR-13 | Observability | Every service: health, readiness, metrics, traces, structured logs |

## 4. Environments and configuration

| Environment | Purpose | Data |
|---|---|---|
| `local` | Development | Recorded datasets + optional live feed |
| `replay` | Backtests, determinism tests | Recorded datasets only, ReplayClock |
| `paper` | Live data, SimBroker | Live feed |
| `live` | Live data, KiteBroker | Live feed |

Configuration via typed settings (`packages/config`), environment variables, and a versioned
`config` table for runtime-tunable parameters (thresholds, rate limits). Every config change is an
event (`config.changed`) so replays reproduce the config in force at the time.

Key settings (non-exhaustive): `ENV`, `CLOCK_MODE`, `REDPANDA_BROKERS`, `POSTGRES_DSN`,
`REDIS_URL`, `OBJECT_STORE_*`, `TEMPORAL_ADDRESS`, `KITE_API_KEY`, `KITE_API_SECRET` (secret),
`LLM_GATEWAY_URL`, `LLM_DAILY_BUDGET`, `UNIVERSE_TIER`, `BELIEF_PUBLISH_INTERVAL_MS`,
`PUSH_CONFLATION_MS`, `NO_EDGE_*`, `RISK_*`.

## 5. Service specifications

Each service MUST provide: `/healthz`, `/readyz`, `/metrics`; structured logging; OTel tracing;
graceful shutdown (commit offsets after side effects); config via `packages/config`.

### 5.1 API gateway (`services/gateway`)
| Aspect | Spec |
|---|---|
| Responsibility | Auth, REST, SSE, command emission, Temporal signals |
| Inputs | HTTP requests |
| Outputs | Responses; events: `analysis.requested`, `approval.given`, `approval.rejected`, `killswitch.toggled`, `alert_rule.changed`, `watchlist.changed` |
| State | Stateless |
| Reads | Redis (hot), Postgres projections |
| Scaling | Horizontal |
| Failure | Degrades to cached data with staleness flags |

### 5.2 Push gateway (`services/push`)
| Aspect | Spec |
|---|---|
| Responsibility | WebSocket sessions, subscriptions, conflation, delivery |
| Inputs | Redis pub/sub `live:*`, `belief:*`, `screener:*`, `alerts:{user}`, `orders:{user}`, `progress:{run}` |
| Outputs | WS messages (§7.3) |
| State | In-memory session registry; per-connection latest-state buffers |
| Scaling | Horizontal with sticky sessions or shared subscription registry in Redis |
| Failure | Client reconnect with `last_seq`; if gap, client re-fetches snapshot |

### 5.3 Conversation service (`services/conversation`)
| Aspect | Spec |
|---|---|
| Responsibility | Sessions, history, context assembly, clarification, citation post-processing |
| Inputs | Chat messages from gateway |
| Outputs | Starts `ChatTurnWorkflow` via Conductor; streams tokens to gateway |
| State | Postgres `conversations`, `messages`; rolling summaries |
| Rules | Max context budget; holdings included only when question references portfolio |

### 5.4 Conductor (`services/conductor`)
| Aspect | Spec |
|---|---|
| Responsibility | Intent classification, workflow selection, snapshot pinning, budgets |
| Intents | `chat.question`, `analysis.deep`, `scan`, `trade.proposal`, `settings` |
| Method | Rules first; LLM classifier (schema-constrained) for free text |
| Outputs | Temporal workflow starts with `snapshot_id`, `budget` |

### 5.5 LLM gateway (`services/llm_gateway`)
| Aspect | Spec |
|---|---|
| Responsibility | Single egress for LLM calls |
| Features | Task-class routing, structured output validation, retries (max N), fallback models, prompt registry, cache, budgets, redaction, tracing |
| Request fields | `task_class`, `prompt_id`, `prompt_version`, `inputs`, `output_schema`, `budget_key`, `snapshot_id` |
| Response fields | `output`, `model`, `tokens_in/out`, `cost`, `latency_ms`, `cache_hit`, `prompt_version` |
| Hard rules | Reject outputs failing schema after retries; refuse when budget exhausted |

### 5.6 Tick ingestor (`services/tick_ingest`)
| Aspect | Spec |
|---|---|
| Responsibility | Broker WS connections, subscriptions, normalisation, gap detection, backfill |
| Inputs | Broker feed; `watchlist.changed`, `view.subscriptions` |
| Outputs | `market.ticks`; `market.gap.detected`; raw tick archive (optional) |
| State | Subscription set; last tick time per instrument |
| Limits | **[VERIFY]** instruments per connection, connections per API key, modes |
| Failure | Exponential backoff reconnect; staleness flag in Redis `status:feed` |

### 5.7 Stream engine (`services/stream_engine`)
| Aspect | Spec |
|---|---|
| Responsibility | Bars, streaming features, online regime filter, signals |
| Inputs | `market.ticks`, model params from Quant core |
| Outputs | `market.bars.1s` (short retention), `market.bars.1m`, `market.signals`; Redis `live:{symbol}` |
| State | Per-symbol rolling windows; restored from TimescaleDB on start |
| Partitioning | By symbol |
| Correctness | Bars closed by event time using Clock; late ticks within grace window amend bar |

### 5.8 Ranking service (`services/ranking`)
| Aspect | Spec |
|---|---|
| Lists | `belief_shift_15m`, `regime_unusual_activity`, `evidence_trend_conflict`, `strongest_calibrated_setups`, `no_edge_watchlist` |
| Inputs | `belief.updated`, `market.signals` |
| Outputs | Redis sorted sets `screener:{list}`; `screener.updated` |
| Method | Incremental score updates; periodic full recompute for consistency |

### 5.9 Sentinel (`services/sentinel`)
| Aspect | Spec |
|---|---|
| Inputs | `belief.updated`, `market.signals`, `evidence.created`, `challenge.raised`, `alert_rule.changed` |
| Outputs | `alert.triggered`; Postgres `notifications`; Redis `alerts:{user}` |
| Rule DSL | Declarative JSON: `{scope, condition, threshold, horizon, cooldown, severity}` |
| Guarantees | Dedup key per (rule, symbol, window); cooldowns |

### 5.10 Scouts (`services/scouts`)
| Scout | Source | Output | Cadence |
|---|---|---|---|
| Price | Broker REST historical, corporate actions | `market.bars.1d`, `corp.actions` | EOD + on demand |
| Filings | Exchange announcements **[VERIFY]** access | `filings.raw` | Poll interval configurable |
| News | Configured feeds/APIs **[VERIFY]** terms | `news.raw` | Poll/stream |
| Flow | FII/DII, F&O OI, bulk/block deals, ban list via nselib **[VERIFY]** | `flows.raw` | EOD / intraday where available |

Every scout: stores raw payload to object store before publishing; dedup by content hash;
adapter interface with health and circuit breaker.

### 5.11 Analysts (`services/analysts`)
| Analyst | Method | Output |
|---|---|---|
| Technical | Code computes signals; optional LLM labels context | `evidence.created` (`source=technical.*`) |
| Fundamental | Code computes ratios/changes; LLM interprets | `evidence.created` (`source=fundamental.*`) |
| Event | LLM extraction from news/filings with source quotes | `evidence.created` (`source=event.*`) |
| Regime | Code regime probs + LLM macro context | `evidence.created` (`source=regime.*`) |

Validation: quoted spans must match stored raw text (normalised); likelihood ratios for LLM-derived
evidence come from calibrated mapping tables by (category, severity), not free LLM numbers.

### 5.12 Skeptic (`services/skeptic`) — check catalogue (§11)
Outputs `challenge.raised {target, type, severity, effect: downweight|widen|block, rationale}`.

### 5.13 Narrator (`services/narrator`)
Composes summaries/answers from tool outputs only; every numeric token in output must appear in
the tool results (post-validation); adds freshness and citations.

### 5.14 Quant core (`services/quant_core`)
Model endpoints and batch jobs (§9). Emits `model.output` records and `evidence.created`
(`source=quant.*`). Loads models by registry alias (`production`, `candidate`).

### 5.15 Belief engine (`services/belief_engine`)
Algorithm in §10. Inputs: `evidence.created`, `challenge.raised`, `model.output`,
`reliability.updated`, `config.changed`. Outputs: `belief.updated`, `forecast.issued`; Redis
`belief:{symbol}`; ledger projection `belief_state_current`.

### 5.16 Auditor (`services/auditor`)
Resolves `forecast.issued` at maturity; emits `forecast.resolved`, `reliability.updated`,
`calibration.report`, `drift.detected`.

### 5.17 OMS (`services/oms`)
Risk Warden (§12), order state machine (§13), broker adapters (`SimBroker`, `KiteBroker`),
reconciliation job, kill switch, audit log.

## 6. Event specifications

### 6.1 Envelope (all events)
| Field | Type | Notes |
|---|---|---|
| `event_id` | UUIDv7 | Time-ordered, globally unique; idempotency key |
| `event_type` | string | e.g. `evidence.created` |
| `schema_version` | int | Increment on breaking change |
| `symbol` | string? | Partition key for per-symbol topics |
| `valid_time` | timestamp (UTC) | When true in the world |
| `known_time` | timestamp (UTC) | When StockSense learned it (Clock) |
| `producer` | string | Service name + version |
| `causation_id` | UUID? | Event that caused this one |
| `correlation_id` | UUID | Groups a workflow/run |
| `snapshot_id` | string? | Pinned snapshot, where applicable |
| `trace` | map | W3C `traceparent` |
| `payload` | object | Type-specific |

### 6.2 Payloads (key fields)
- **`market.ticks`**: `instrument_token`, `ltp`, `volume`, `bid/ask` (if mode allows), `exchange_ts`, `recv_ts`.
- **`market.bars.{1s,1m,1d}`**: `open, high, low, close, volume, vwap, trades?`, `bar_start`, `bar_end`, `is_final`.
- **`market.signals`**: `signal_type`, `value`, `threshold`, `window`, `z_score?`.
- **`news.raw` / `filings.raw`**: `source`, `url`, `title`, `published_at`, `content_hash`, `raw_ref`, `symbols[]`, `category?`, `story_cluster_id`.
- **`flows.raw`**: `flow_type`, `values`, `as_of_date`.
- **`evidence.created`**: `evidence_id`, `symbol`, `source`, `analyst`, `claim`, `direction` (−1..1), `horizons[]`, `lr_by_scenario{}`, `strength_bucket`, `corroboration`, `cluster_id`, `half_life`, `falsifier`, `quotes[]`, `raw_refs[]`, `model_version?`, `prompt_version?`.
- **`challenge.raised`**: `challenge_id`, `target_type` (evidence|belief|proposal), `target_id`, `check`, `severity`, `effect`, `rationale`, `resolved`.
- **`belief.updated`**: `symbol`, `horizon`, `version`, `scenario_probs{}`, `quantiles{q05..q95}`, `regime_probs{}`, `confidence`, `no_edge`, `no_edge_reasons[]`, `evidence_ids[]`, `challenge_ids[]`, `model_versions{}`.
- **`forecast.issued`**: `forecast_id`, `belief_version`, `symbol`, `horizon`, `issue_known_time`, `maturity_time`, `scenario_probs`, `quantiles`, `baseline_quantiles`.
- **`forecast.resolved`**: `forecast_id`, `realised_return`, `realised_scenario`, `brier`, `log_score`, `crps`, `covered_{50,80,90}`, `width_80`.
- **`reliability.updated`**: `source`, `regime`, `horizon`, `weight`, `weight_uncertainty`, `n_obs`.
- **`alert.triggered`**: `alert_id`, `rule_id`, `symbol?`, `severity`, `summary`, `cause_event_ids[]`.
- **`order.*`**: `order_id`, `proposal_id`, `symbol`, `side`, `qty`, `order_type`, `limit_price?`, `state`, `broker_order_id?`, `reason?`, `risk_results[]`.
- **`config.changed`**: `key`, `old`, `new`, `actor`.

### 6.3 Topics
| Topic | Partitions key | Retention **[DECISION]** |
|---|---|---|
| `market.ticks` | symbol | Hours–days (archive to object store) |
| `market.bars.1s` | symbol | Hours |
| `market.bars.1m`, `.1d` | symbol | Weeks (TimescaleDB is long-term store) |
| `market.signals` | symbol | Weeks |
| `news.raw`, `filings.raw`, `flows.raw` | symbol/none | Weeks (raw in object store) |
| `evidence.created`, `challenge.raised`, `belief.updated`, `forecast.*`, `reliability.updated`, `order.*`, `config.changed` | symbol/none | Long (also persisted to ledger) |
| `alert.triggered` | user | Weeks |
| `*.dlq` | — | Long |

### 6.4 Schema evolution
Additive changes → same `schema_version`; breaking → increment and dual-publish during migration.
CI runs compatibility checks against the schema registry export in `packages/schemas`.

## 7. API specifications

### 7.1 REST (prefix `/v1`)
| Method | Path | Purpose |
|---|---|---|
| GET | `/dashboard` | Snapshot: market status, watchlist quotes + belief summaries, screener lists, unread alerts, `seq` |
| GET | `/stocks/{symbol}` | Stock page: quote, beliefs per horizon, regime, evidence, challenges, track record |
| GET | `/stocks/{symbol}/evidence` | Paginated evidence with filters (source, time, active) |
| GET | `/evidence/{id}` | Evidence detail with quotes and raw refs |
| GET | `/stocks/{symbol}/forecasts` | Historical forecasts and resolutions |
| GET | `/calibration` | Calibration metrics by horizon/regime/source, rolling windows |
| POST | `/analysis/{symbol}` | Request deep analysis → `run_id` |
| GET | `/analysis/runs/{run_id}` | Run status/result |
| GET | `/analysis/runs/{run_id}/stream` | SSE progress |
| POST | `/chat/sessions` | Create session |
| POST | `/chat/sessions/{id}/messages` | Send message → SSE stream of answer |
| GET/PUT | `/watchlist` | Manage watchlist |
| GET/POST/PUT/DELETE | `/alerts/rules` | Alert rules CRUD |
| GET | `/alerts` | Notifications; `POST /alerts/{id}/read` |
| GET | `/proposals` | Trade proposals |
| POST | `/proposals/{id}/approve` / `/reject` | Signals TradeProposalWorkflow |
| GET | `/orders`, `/orders/{id}` | Orders with state history |
| POST | `/killswitch` | Toggle kill switch (requires re-auth) |
| GET | `/portfolio` | Holdings/positions snapshot (read-only sync) |
| GET | `/system/status` | Feed status, source health, market status |

### 7.2 SSE
Event types: `token`, `citation`, `stage` (deep analysis), `error`, `done`.

### 7.3 WebSocket protocol
Client → server:
- `subscribe {channels: ["live:INFY","belief:INFY","screener:*","alerts","orders"], last_seq?}`
- `unsubscribe {channels}`
- `ping`

Server → client (all carry `seq`, `ts`):
- `quote {symbol, ltp, chg, vol, indicators}`
- `belief {symbol, horizon, scenario_probs, quantiles, regime, no_edge, version}`
- `screener {list, items[]}`
- `alert {alert}`
- `order {order}`
- `status {feed, market}`
- `resync_required` — client must re-fetch `/dashboard`

## 8. Data model

### 8.1 Schemas
- `market` (TimescaleDB): `bars_1m`, `bars_1d`, `bars_1s` (short retention), `features_1m`,
  `features_1d`, `corp_actions`, `instruments`.
- `ledger`: `events` (append-only), `evidence`, `challenges`, `belief_versions`, `forecasts`,
  `forecast_resolutions`, `reliability_weights`, `snapshots`, `config_versions`.
- `projection`: `belief_state_current`, `evidence_active`, `screener_lists`.
- `app`: `users`, `watchlists`, `alert_rules`, `notifications`, `conversations`, `messages`,
  `settings`.
- `trading`: `proposals`, `orders`, `order_transitions`, `fills`, `positions_snapshot`,
  `reconciliations`, `killswitch_log`.
- `docs`: `documents` (news/filings metadata), `document_chunks` (text + `embedding vector`).

### 8.2 Bitemporal columns
All fact tables include `valid_time`, `known_time`; queries use `known_time <= :as_of`. Corrections
insert new rows (never update facts).

### 8.3 Key tables (selected columns)
- `ledger.evidence(evidence_id PK, symbol, source, analyst, claim, direction, horizons, lr_by_scenario jsonb, cluster_id, corroboration, half_life, falsifier, quotes jsonb, raw_refs jsonb, valid_time, known_time, model_version, prompt_version, correlation_id)`
- `ledger.belief_versions(symbol, horizon, version, scenario_probs jsonb, quantiles jsonb, regime_probs jsonb, confidence, no_edge, no_edge_reasons, evidence_ids, challenge_ids, known_time, PK(symbol,horizon,version))`
- `ledger.forecasts(forecast_id PK, symbol, horizon, belief_version, issue_known_time, maturity_time, scenario_probs, quantiles, baseline_quantiles)`
- `ledger.forecast_resolutions(forecast_id PK/FK, realised_return, realised_scenario, brier, log_score, crps, covered_50, covered_80, covered_90, width_80, resolved_known_time)`
- `ledger.reliability_weights(source, regime, horizon, weight, weight_sd, n_obs, known_time)`
- `trading.orders(order_id PK, proposal_id, symbol, side, qty, order_type, limit_price, state, broker_order_id, created_known_time)` + `order_transitions(order_id, from_state, to_state, reason, actor, known_time)`

### 8.4 Indexing and retention
- Hypertables on bars/features partitioned by time; compression after N days **[DECISION]**.
- Continuous aggregates: 5m/15m/1h from `bars_1m`.
- `ledger.events` partitioned by month; indexes on `(symbol, known_time)`.
- pgvector index on `document_chunks.embedding` **[VERIFY]** index types available.

### 8.5 Redis keys
| Key | Type | Content |
|---|---|---|
| `live:{symbol}` | hash + pub/sub | Latest quote and live indicators |
| `belief:{symbol}:{h}` | hash + pub/sub | Current belief snapshot |
| `screener:{list}` | sorted set | Ranked symbols |
| `status:feed`, `status:market`, `status:source:{name}` | string/hash | Health |
| `killswitch` | string | `on/off` (mirrors DB) |
| `idem:{consumer}:{event_id}` | string (TTL) | Idempotency |
| `lock:{name}` | string (TTL) | Distributed locks |
| `ratelimit:{key}` | counter | Rate limiting |

## 9. Model specifications

### 9.1 Horizons and scenarios
Default horizons: intraday nowcast (to close), 1d, 5d, 20d **[DECISION]**. Scenarios per horizon
defined by thresholds on forward return relative to volatility-scaled bands, e.g. `rerate` if
return > +k·σ_h, `derate` if < −k·σ_h, else `range` (k configurable).

### 9.2 Volatility
- EOD: EWMA (λ configurable) and GARCH(1,1)-family via `arch` **[VERIFY]** API.
- Intraday: realized volatility from 1-minute returns with time-of-day seasonal profile.

### 9.3 Regime
- Gaussian HMM (2–4 states) on returns + volatility features, fit on rolling window (EOD).
- Online forward filtering intraday; states mapped to labels (calm/trending/stressed) by emission stats.

### 9.4 Return distribution
- Baselines: random walk (empirical), EWMA-normal.
- Primary: quantile gradient-boosting models per horizon (q05…q95) with point-in-time features.
- Scenario-conditional components derived by conditioning quantile outputs on scenario bands.

### 9.5 Conformal calibration
- EOD: split conformal on rolling calibration window per horizon/regime.
- Intraday: adaptive conformal updates of the miscoverage level **[VERIFY]** algorithm details.

### 9.6 Evaluation metrics
| Metric | Definition |
|---|---|
| Brier | Mean over forecasts of Σ_k (p_k − 1[k realised])² |
| Log score | Mean −log p_realised |
| CRPS | Via `properscoring` or quantile approximation **[VERIFY]** |
| Coverage_x | Share of realised returns inside x% interval |
| Width_x | Mean width of x% interval (sharpness) |
| ECE | Expected calibration error over probability bins |
| PIT | Probability integral transform histogram uniformity |

### 9.7 Promotion gate
Candidate promoted only if, on the same replay window: coverage within tolerance of nominal,
CRPS ≤ current, ECE ≤ current + ε, no regime where coverage breaches tolerance.

## 10. Belief engine algorithm

1. On `evidence.created`: validate, attach cluster, compute effective weight
   `ω_i = w(s_i, r) · γ(c_i) · d(Δt_i, h_i)`.
2. `L_k = L_k^prior(h, r) + τ(h, r) · Σ_i ω_i · log LR_{i,k}`; `p = softmax(L)`.
3. Mixture distribution from scenario-conditional components; apply conformal adjustment → quantiles.
4. Apply challenges: `downweight` → multiply target ω by factor; `widen` → inflate quantile
   spread; `block` → marks belief `actionable=false`.
5. Evaluate no-edge conditions (ARCHITECTURE §6.5).
6. Publish if materiality threshold exceeded or publish interval elapsed.
7. Periodically (e.g. every minute) re-apply decay to all active evidence even without new input.
8. Deterministic mode: evidence processed in `(known_time, event_id)` order; floating point
   operations use fixed ordering; outputs must be identical across replays.

Reliability weights: per (source, regime, horizon), Bayesian shrinkage of the source's
incremental log-score improvement over baseline toward a prior mean, with `weight_sd` reflecting
sample size. New sources start with low prior weight.

Tempering `τ`: fitted by the Auditor on rolling windows to minimise log score / ECE of scenario
probabilities.

## 11. Skeptic check catalogue

| Check | Type | Trigger | Effect |
|---|---|---|---|
| Stale data | code | Last input older than threshold for its tier | widen / block |
| Single-source | code | Event evidence with corroboration = 1 | downweight |
| Quote mismatch | code | Quoted span not found in raw doc | reject evidence |
| Contradiction | code+LLM | Evidence items with opposing claims on same fact | downweight both / flag |
| Look-ahead risk | code | `valid_time` > `known_time` or source published after `as_of` | reject |
| Sensitivity | code | Removing any single item flips top scenario | widen; block proposals |
| Concentration | code | One cluster > X% of total effective weight | downweight cluster |
| Regime mismatch | code | Evidence type historically unreliable in current regime | downweight |
| Narrative critique | LLM | Deep analysis only: missing counter-evidence, overreach | flag (no numeric effect unless mapped) |
| Proposal sanity | code | Proposal inconsistent with belief/no-edge | block |

## 12. Risk Warden rules

| Rule | Parameter |
|---|---|
| Max position value per symbol | `RISK_MAX_POSITION_VALUE` |
| Max portfolio gross exposure | `RISK_MAX_GROSS_EXPOSURE` |
| Max sector exposure | `RISK_MAX_SECTOR_PCT` |
| Max daily realised+unrealised loss | `RISK_MAX_DAILY_LOSS` → auto kill switch |
| Max orders per minute | `RISK_MAX_ORDERS_PER_MIN` **[VERIFY]** regulatory thresholds |
| F&O ban list | Block symbols in ban |
| Circuit proximity | Block if price within X% of circuit limit |
| Liquidity | Qty ≤ Y% of recent average volume |
| Market status | Only during allowed session windows |
| Price band | Limit price within Z% of LTP |
| Duplicate detection | Same symbol/side/qty within window blocked |
| Belief consistency | Proposal must match non-no-edge, actionable belief |

All rules evaluated; every result recorded in `risk_results[]`. Any failure → `rejected`.

## 13. OMS state machine

| From | Event | To |
|---|---|---|
| — | proposal created | `proposed` |
| `proposed` | all risk checks pass | `risk_checked` |
| `proposed` | any risk fail / Skeptic block | `rejected` |
| `risk_checked` | approval requested | `awaiting_approval` |
| `awaiting_approval` | user approve | `approved` |
| `awaiting_approval` | user reject | `rejected` |
| `awaiting_approval` | timeout | `expired` |
| `approved` | kill switch on | `cancelled` |
| `approved` | broker accepts | `submitted` |
| `submitted` | partial fill | `partially_filled` |
| `submitted`/`partially_filled` | full fill | `filled` |
| `submitted` | broker reject | `broker_rejected` |
| `submitted` | cancel confirmed | `cancelled` |
| `filled` | reconciliation match | `reconciled` |

Broker interface: `place_order`, `modify_order`, `cancel_order`, `get_order`, `get_orders`,
`get_positions`, `get_holdings`. `SimBroker` fills using replay/live quotes with configurable
slippage and latency models.

## 14. Replay harness

- Datasets: manifests pointing to recorded topic dumps and object-store raw payloads for a period.
- Modes: `deterministic` (single consumer thread per partition, fixed ordering, LLM responses
  served from recorded cache) and `realistic` (parallel, LLM live or cached).
- Outputs: ledger written to an isolated schema/DB; comparison tool diffs outputs across runs.
- LLM cache: every LLM call recorded by (prompt version, input hash, model) so deterministic
  replays never call providers.

## 15. Testing strategy

| Level | What | Tools |
|---|---|---|
| Unit | Domain logic, math, validators | pytest |
| Property | Belief invariants (probs sum to 1, monotonic decay, challenges never raise confidence), bar builder invariants | hypothesis |
| Contract | Event schema compatibility; API schema | schema diff in CI |
| Integration | Services with real Redpanda/Postgres/Redis | testcontainers / compose |
| Replay | Recorded week → identical outputs; calibration regression | replay harness |
| Fault | Kill services mid-workflow; broker disconnects; Redis flush | scripted chaos |
| Load | WS fan-out, tick throughput per tier | locust/k6 |
| LLM evals | Extraction accuracy on labelled set; quote validity; refusal of numbers | custom eval suite |

## 16. Observability requirements

Metrics (minimum): `tick_to_screen_seconds` (histogram), `event_to_belief_seconds`,
`consumer_lag{group,topic}`, `ws_connections`, `ws_conflated_drops_total`,
`belief_updates_total`, `no_edge_ratio`, `llm_tokens_total{task}`, `llm_cost_total`,
`llm_latency_seconds`, `evidence_rejected_total{reason}`, `challenges_total{check}`,
`orders_total{state}`, `risk_rejections_total{rule}`, `coverage_80{horizon,regime}`.

Dashboards: Market-hours health, Real-time latency, Agents & LLM, Calibration, Trading.
Alerts: feed down, consumer lag > threshold, coverage breach, LLM budget 80%/100%,
reconciliation mismatch, kill switch toggled.

## 17. ADR template (`docs/adr/NNNN-title.md`)

```
# ADR NNNN: <title>
Status: proposed | accepted | superseded by NNNN
Date:
Context:
Decision:
Alternatives considered:
Consequences:
Verification notes:
```

Initial ADRs required (Phase 00): 0001 monorepo & packaging; 0002 pinned stack versions;
0003 Kafka client library; 0004 stream processing approach; 0005 agent framework; 0006 LLM gateway;
0007 horizons & scenarios; 0008 correlation discount form; 0009 universe tier for v1;
0010 data sources for news/filings/flows.

## 18. Verification register

| ID | Item | Verify against | Needed by | Status |
|---|---|---|---|---|
| V1 | Kite Connect pricing and what it includes (historical data, WebSocket) | Zerodha official docs | Phase 00 | **Done** — ₹500/mo per API key, includes REST + historical + WebSocket. `docs/research/broker.md`. |
| V2 | KiteTicker instrument limits per connection, connections per key, modes | Kite Connect docs | Phase 02 | **Done** — 3,000 instruments/connection, 3 connections/key. `docs/research/broker.md`. |
| V3 | Access token validity and re-login requirements | Kite Connect docs | Phase 02 | **Done** — expires daily ~06:45–07:30 IST, manual re-login required, no refresh token. `docs/research/broker.md`. |
| V4 | Granularity of retail tick feed | Kite Connect docs | Phase 02 | **Done** — per-request lookback caps (60d for 1-min up to 2000d for daily). `docs/research/broker.md`. |
| V5 | NSE/BSE data terms of use for automated access | NSE/BSE sites | Phase 00 | **Done, open grey area** — NSE ToU explicitly prohibits automated scraping without consent; treat as personal-use-only, non-critical, non-redistributed. `docs/research/exchange-data.md`. |
| V6 | nselib / jugaad-data current functionality and maintenance | Project repos | Phase 04 | **Done, tested live** — bulk/block deals, ban list, constituents work via `nselib`; `cash_market` broken on import (use `nsdl_fpi`); `xlrd` must be pinned. `docs/research/nse-libraries.md`. |
| V7 | News source licensing/terms | Provider terms | Phase 05 | **Done** — BSE Corporate Announcements RSS + Economic Times Markets RSS chosen for v1. `docs/research/news-sources.md`. |
| V8 | SEBI retail algo framework: algo IDs, static IP, order-rate thresholds | SEBI circulars, broker notices | Phase 07/08 | **Initial pass done** — static IP whitelisting for order endpoints, 10 orders/sec threshold before Algo-ID registration required; re-verify against primary circular text before Phase 07/08. `docs/research/regulation.md`. |
| V9 | Temporal Python SDK features (signals, timers, versioning) | Temporal docs | Phase 06 | Not yet researched — deferred to Phase 06 per original schedule. |
| V10 | TimescaleDB / Redpanda licence terms for your use | Vendor licences | Phase 00 | **Done** — both dual-licensed (TSL / BSL respectively), free for self-hosted personal use, restricted only from being resold as a hosted service. `docs/research/tooling.md`. |
| V11 | pgvector index types on chosen Postgres | pgvector docs | Phase 05 | Not yet researched — deferred to Phase 05 per original schedule. |
| V12 | `arch`, `hmmlearn`, `MAPIE`, `properscoring` APIs | Library docs | Phase 03 | Versions/maintenance checked in `docs/research/tooling.md` (Phase 00 pass); `hmmlearn` and `properscoring` flagged low-velocity/likely-unmaintained — full API verification still deferred to Phase 03. |
| V13 | Adaptive conformal inference method details | Original papers | Phase 03 | Not yet researched — deferred to Phase 03 per original schedule. |
| V14 | NSE trading session timings and holiday calendar source | NSE | Phase 02 | **Done** — session timings recorded; holiday calendar to be manually transcribed into `packages/config` yearly, not scraped at runtime. `docs/research/exchange-data.md`. |
