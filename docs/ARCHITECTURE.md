# StockSense — System Architecture

| Field | Value |
|---|---|
| Document | Architecture |
| Status | Draft v1 |
| Related | `PRD.md`, `TRD.md`, `phases/*` |

---

## 1. Overview

StockSense is an event-driven, event-sourced, multi-agent system. Market data, filings, news and
flows enter as events; deterministic services and LLM agents convert them into **evidence**; a
**Belief engine** maintains calibrated beliefs per stock; real-time services push changes to the
web app; an **Auditor** scores past forecasts and feeds the results back into how evidence is
weighted.

```mermaid
flowchart TB
  subgraph Client
    WEB[Web app]
  end
  subgraph Edge
    GW[API gateway]
    PUSH[Push gateway]
    CONV[Conversation service]
  end
  subgraph Orchestration
    COND[Conductor]
    WF[Durable workflows - Temporal]
    LLMGW[LLM gateway]
  end
  BUS[(Event bus - Redpanda)]
  subgraph Realtime[Real-time path]
    TICK[Tick ingestor]
    STREAM[Stream engine]
    RANK[Ranking service]
    SENT[Sentinel]
  end
  subgraph Agents[LLM agents]
    SCOUT[Scouts]
    ANA[Analysts]
    SKEP[Skeptic]
    NARR[Narrator]
  end
  subgraph Core[Deterministic core]
    QUANT[Quant core]
    BELIEF[Belief engine]
    AUD[Auditor]
    OMS[Risk Warden + OMS]
  end
  subgraph Storage
    REDIS[(Redis)]
    TSDB[(TimescaleDB)]
    PG[(Postgres ledger)]
    OBJ[(Object store)]
  end
  WEB <--> GW
  WEB <--> PUSH
  GW --> CONV --> COND --> WF
  WF --> LLMGW
  TICK --> BUS
  BUS <--> STREAM & RANK & SENT & SCOUT & ANA & SKEP & QUANT & BELIEF & AUD & OMS
  PUSH <-- REDIS
  Core --> Storage
  Realtime --> Storage
```

## 2. Architectural principles

| # | Principle | Why | How it is enforced |
|---|---|---|---|
| P1 | Three speeds of analysis | LLMs are too slow/expensive for ticks | Instant = code; Fast = event-triggered LLM; Deep = on-demand workflows |
| P2 | Event-sourced core | Traceability, rebuildability | Evidence, beliefs, forecasts, orders are immutable events; projections derived |
| P3 | Bitemporal data | No look-ahead bias | Every fact has `valid_time` and `known_time`; queries are "as of known_time" |
| P4 | Replay = backtest | One code path for backtest/paper/live | Injected `Clock`; replay harness feeds recorded events |
| P5 | Code computes, LLMs interpret | Reproducibility, no fabricated numbers | LLM outputs validated to schemas; numbers come only from tools |
| P6 | Durable, idempotent processing | Crash safety | Temporal workflows; idempotency keys; consumer offsets committed after effects |
| P7 | Snapshot pinning | Consistent views across agents | Every workflow run references one content-hashed snapshot |
| P8 | Layered trading safety | Prevent runaway exposure | Skeptic veto, hard risk limits, kill switch, reconciliation, human approval |
| P9 | Honest abstention | Avoid false confidence | Belief engine emits `no_edge` under defined conditions |
| P10 | Observable by default | Debuggability | OpenTelemetry traces tick→screen; metrics and LLM traces everywhere |

## 3. Cross-cutting concepts

### 3.1 Three speeds

| Speed | Latency target | Triggered by | Work done | LLM? |
|---|---|---|---|---|
| Instant | ≤ 1 s tick→screen **[TARGET]** | Every tick / every second | Bars, indicators, realized vol, anomalies, online regime filter, screener | No |
| Fast | ≤ 10 s event→belief **[TARGET]** | News, filing, flow event, signal crossing | Evidence extraction, Skeptic quick checks, belief update, alerts | Yes (small, bounded) |
| Deep | Tens of seconds, streamed **[TARGET]** | User opens stock / chat / schedule | Full analyst pass, Skeptic critique, narrative | Yes (budgeted) |

### 3.2 Evidence → belief model
Everything the system "knows" about a stock is an **evidence item**. Agents and models do not
vote; they emit evidence. The Belief engine is the only component that turns evidence into
probabilities. This separation makes it possible to score and reweight evidence sources.

### 3.3 Bitemporal facts
Every stored fact carries:
- `valid_time` — when the fact was true in the world (e.g. quarter end, bar timestamp).
- `known_time` — when StockSense learned it (ingestion time; in replay, simulated time).

All analytical queries filter `known_time <= as_of`. A June-quarter result published in August is
invisible to any computation "as of" July.

### 3.4 Injected clock
Every service obtains time from a `Clock` abstraction:
- `LiveClock` — wall time (IST-aware), used in production.
- `ReplayClock` — driven by the replay harness from recorded event times; can run faster than
  real time.
Timers, schedules, decay calculations and "as of" queries all use the clock.

### 3.5 Snapshots
A snapshot is an immutable reference to the data state used by a run: a content hash over
(market data watermark, evidence ledger offset, model versions, config version). Deep-analysis
and chat workflows pin a snapshot at start; all agents in the run read through it.

### 3.6 Event envelope
Every event shares an envelope (full spec in TRD §6.1): `event_id`, `event_type`,
`schema_version`, `symbol` (partition key where applicable), `valid_time`, `known_time`,
`producer`, `causation_id`, `correlation_id`, `snapshot_id` (optional), `payload`.

## 4. Component architecture

### 4.1 Client
**Web app.** Loads an initial snapshot via REST, then subscribes over WebSocket for deltas.
Streams chat via SSE. The UI is intentionally thin; all logic lives in the backend.

### 4.2 Edge layer

**API gateway (FastAPI)**
- Auth (JWT, single-user in v1), rate limiting, request validation.
- REST: dashboard snapshot, stock page, evidence, forecasts, calibration, alerts, orders,
  approvals, settings.
- SSE: chat streaming, deep-analysis progress.
- Emits commands (e.g. `analysis.requested`, `approval.given`) and signals Temporal workflows.

**Push gateway**
- Holds WebSocket connections; tracks per-session subscriptions (visible symbols, channels).
- Subscribes to Redis pub/sub channels (`live:{symbol}`, `screener:*`, `alerts:{user}`,
  `orders:{user}`).
- Conflation: sends at most the latest state per symbol per interval (default 250–500 ms).
- Backpressure: drops intermediate states for slow clients; never queues unbounded.
- Heartbeats, reconnect with resume token (client re-fetches snapshot on resume gap).

**Conversation service**
- Session state, message history, summarised long-term conversation memory.
- Context assembly: resolves entities (symbols, sectors), fetches belief states, watchlist and
  holdings via tools, builds a bounded context for the Conductor.
- Clarification policy: ambiguous intent → ask one clarifying question.
- Response post-processing: attach evidence citations, freshness labels, disclaimers.

### 4.3 Orchestration layer

**Conductor**
- Classifies intent: `chat.question`, `analysis.deep`, `scan`, `trade.proposal`, `settings`.
- Selects workflow, pins snapshot, sets budget, starts Temporal workflow.
- Hybrid: rules first (explicit commands, UI actions), small LLM classifier for free text.

**Durable workflows (Temporal)** **[VERIFY]** current Python SDK capabilities
- `DeepAnalysisWorkflow(symbol, horizons, snapshot)`
- `ChatTurnWorkflow(session, message, snapshot)`
- `TradeProposalWorkflow(proposal)` — waits for human signal with timeout
- `EodWorkflow(date)` — end-of-day recomputation and audits
- `ReplayWorkflow(period, config)` — orchestrates replays
Agent logic runs inside activities; activities are idempotent and retried with backoff.

**LLM gateway**
- Single egress for all LLM calls. Model routing by task class (extraction, critique, narration,
  classification).
- Structured outputs: every call declares a Pydantic schema; invalid outputs are retried then
  rejected.
- Prompt registry: versioned prompts; prompt version is recorded on every output.
- Caching by (prompt version, input hash, model).
- Budgets per workflow and per day; hard stop when exceeded.
- Redaction: strips portfolio values unless the task needs them.
- Traces to Langfuse **[VERIFY]**.

### 4.4 Event backbone
**Redpanda** (Kafka API). Topics partitioned by `symbol` so per-stock ordering holds. Schemas
generated from Pydantic models, versioned, compatibility-checked in CI. Retention per topic (TRD
§6.3). Dead-letter topics per consumer group.

### 4.5 Real-time path

**Tick ingestor**
- Maintains broker WebSocket connection(s) (Kite `KiteTicker`) **[VERIFY]** instrument limits
  per connection and subscription modes.
- Dynamic subscriptions driven by the watchlist + universe tier + currently viewed symbols.
- Normalises ticks → `market.ticks`; detects gaps; on reconnect backfills minute bars from REST
  historical API **[VERIFY]**.
- Writes raw tick batches to object store (optional, for tick-level replay).

**Stream engine**
- Consumes `market.ticks`; builds 1 s and 1 min bars; forwards closed 1 min bars to TimescaleDB.
- Streaming features: returns, rolling realized volatility, VWAP deviation, volume z-score vs
  time-of-day profile, range expansion, gap detection.
- Online regime filtering (HMM forward recursion) per symbol and for the index.
- Emits `market.bars.*` and `market.signals` (threshold crossings, anomalies).
- Implementation: async Python consumers first; Flink/other stream processor only if throughput
  requires **[DECISION]**.

**Ranking service**
- Maintains incremental top-N lists: `belief_shift_15m`, `regime_unusual_activity`,
  `evidence_trend_conflict`, `strongest_calibrated_setups`, `no_edge_watchlist`.
- Writes lists to Redis (`screener:{list}`) and publishes change notifications.

**Sentinel**
- Evaluates user alert rules against `belief.updated`, `market.signals`, `evidence.created`.
- De-duplication, cooldowns, severity; persists notifications; publishes to `alerts:{user}`.

### 4.6 Agent layer (LLM-powered)

| Agent | Input | Output | Speed |
|---|---|---|---|
| News Scout | News feeds | `news.raw` normalised, deduplicated, clustered by story | Fast |
| Filings Scout | Exchange announcements | `filings.raw` with category/severity | Fast |
| Price Scout (code) | Broker REST | Historical bars, corporate actions | Instant/EOD |
| Flow Scout (code) | Exchange/public stats | FII/DII, F&O OI, bulk/block deals, ban list | EOD/intraday |
| Technical Analyst | Signals, bars | Evidence items (code-computed, LLM-labelled) | Instant/Fast |
| Fundamental Analyst | Financials, ratios | Evidence items | Deep/EOD |
| Event Analyst | News/filings | Evidence items with corroboration | Fast |
| Regime Analyst | Regime probs, macro | Evidence items | Fast/EOD |
| Skeptic | Evidence, beliefs, proposals | `challenge.raised` | Fast/Deep |
| Narrator | Belief states, evidence | Summaries and chat answers | Deep/chat |

Agent rules:
1. Agents call deterministic tools for every number.
2. Agent outputs are schema-validated evidence/challenges/narratives.
3. Evidence extraction must quote the source span it is based on; quotes are validated against
   the stored raw document (prevents fabricated evidence).
4. Agents never publish beliefs, orders or probabilities.

### 4.7 Deterministic core

**Quant core** — model services (TRD §9):
- Volatility: EWMA and GARCH-family (EOD); intraday realized vol with time-of-day seasonality.
- Regime: Gaussian HMM (EOD fit, online filtering intraday).
- Return distribution: quantile models per horizon (e.g. gradient boosting with quantile loss),
  baseline random-walk and EWMA models always computed for comparison.
- Conformal layer: split conformal (EOD) and adaptive conformal updates (intraday) **[VERIFY]**
  method details.
- Emits model outputs as evidence items (`source=quant.*`) and as distribution components used
  by the Belief engine.

**Belief engine** — the heart (algorithm in §6):
- Stateful per (symbol, horizon); consumes evidence and challenges; applies reliability weights,
  correlation discounting, time decay and calibration tempering.
- Publishes `belief.updated` (rate-limited per symbol) and `forecast.issued` at defined cadences.
- Emits `no_edge` when conditions in §6.5 hold.

**Auditor**
- Resolves forecasts at horizon maturity using realised prices (bitemporally correct).
- Scores: Brier, log score, CRPS, interval coverage and width, calibration curves.
- Updates reliability weights per (source, analyst, regime, horizon).
- Drift detection; triggers retraining pipeline; publishes calibration reports.

**Risk Warden + OMS** (§8)
- Pre-trade risk checks, order state machine, broker adapters (`SimBroker`, `KiteBroker`),
  reconciliation, kill switch, audit.

### 4.8 Storage

| Store | Holds | Why |
|---|---|---|
| Redis | Latest quotes, live indicators, current belief snapshots, screener lists, pub/sub, locks, idempotency keys, rate limits | Millisecond reads, fan-out |
| TimescaleDB | 1 s (short retention) / 1 min / 1 d bars, features, continuous aggregates | Time-series queries, compression |
| Postgres ledger | Event store (evidence, beliefs, forecasts, challenges, orders), projections, users, watchlists, alert rules, conversations, notifications, reliability weights; pgvector embeddings | Transactions, traceability, semantic search |
| Object store | Raw payloads, Parquet snapshots, model artifacts, replay datasets, raw tick archives | Cheap immutable storage |

TimescaleDB and the ledger may share one Postgres cluster in v1 (separate schemas).

### 4.9 Learning pipeline
- **Dagster** jobs: feature backfills, model training, replay evaluations.
- **MLflow**: model registry and experiment tracking.
- Promotion gate: candidate model must match or beat the current model's calibration and
  sharpness on a replay window; promotion is an explicit, logged action.

## 5. Key flows

### 5.1 Opening the app
```mermaid
sequenceDiagram
  participant W as Web app
  participant G as API gateway
  participant R as Redis
  participant P as Postgres
  participant PG as Push gateway
  W->>G: GET /v1/dashboard
  G->>R: latest quotes, beliefs, screener
  G->>P: watchlist, alerts, settings
  G-->>W: snapshot (with sequence numbers)
  W->>PG: WS connect + subscribe(symbols, channels, last_seq)
  PG-->>W: deltas (conflated)
```

### 5.2 Tick to screen
```mermaid
sequenceDiagram
  participant K as Broker feed
  participant T as Tick ingestor
  participant B as Redpanda
  participant S as Stream engine
  participant BE as Belief engine
  participant R as Redis
  participant PG as Push gateway
  K->>T: tick
  T->>B: market.ticks
  B->>S: consume
  S->>R: live:{symbol} quote + indicators
  S->>B: market.signals (if threshold crossed)
  B->>BE: signal as evidence
  BE->>R: belief snapshot (rate-limited)
  BE->>B: belief.updated
  R-->>PG: pub/sub
  PG-->>PG: conflate
```

### 5.3 News / filing to belief
1. Scout ingests item → stores raw payload → publishes `news.raw`/`filings.raw`.
2. Event Analyst extracts candidate evidence (LLM, structured, with source quotes).
3. Quote validation against raw document; corroboration count from story clustering.
4. Skeptic quick checks (single-source, staleness, contradiction) → optional `challenge.raised`.
5. Belief engine applies evidence (and challenges) → `belief.updated`.
6. Ranking/Sentinel react; Push gateway delivers to UI.

### 5.4 Chat question
1. Gateway → Conversation service (session, context assembly).
2. Conductor classifies intent, pins snapshot, starts `ChatTurnWorkflow`.
3. Workflow calls tools (belief read, evidence query, calibration stats, holdings).
4. If beliefs are stale beyond threshold → trigger fast refresh or state staleness.
5. Narrator composes answer with citations; streamed via SSE.

### 5.5 Deep analysis
1. User opens stock → cached view returned immediately.
2. If stale → `DeepAnalysisWorkflow` starts: refresh data → run analysts in parallel → Skeptic
   critique → Belief update → Narrator.
3. Each stage emits progress events → SSE to UI.

### 5.6 Trade proposal
```mermaid
stateDiagram-v2
  [*] --> proposed
  proposed --> risk_checked: Risk Warden pass
  proposed --> rejected: Risk fail / Skeptic block
  risk_checked --> awaiting_approval
  awaiting_approval --> approved: user approves
  awaiting_approval --> expired: timeout
  awaiting_approval --> rejected: user rejects
  approved --> submitted: broker accepts
  submitted --> filled
  submitted --> partially_filled
  partially_filled --> filled
  submitted --> cancelled
  submitted --> broker_rejected
  filled --> reconciled
```

### 5.7 End of day
`EodWorkflow`: final bars → EOD features → EOD models (vol, regime fit, quantiles, conformal) →
full evidence refresh → belief recomputation → forecasts issued → Auditor resolves matured
forecasts → reliability weights updated → drift checks → calibration report → optional
retraining trigger.

## 6. Belief engine design

### 6.1 State
Per (symbol, horizon `h`):
- Scenario log-scores `L_k` for scenarios `k ∈ {rerate, range, derate}` (configurable).
- Scenario-conditional return distributions (from Quant core) → mixture distribution.
- Regime probabilities (from Stream engine / Quant core).
- Evidence set with effective weights.
- Version counter and last-update `known_time`.

### 6.2 Update rule (conceptual)
For each active evidence item `i` with likelihood ratios `LR_{i,k}` against scenario `k`:

```
L_k = L_k^prior + τ · Σ_i  w(s_i, r) · γ(c_i) · d(Δt_i, h_i) · log LR_{i,k}
p_k = softmax_k(L_k)
```

- `L_k^prior` — base rates for the horizon and regime (from historical frequencies).
- `w(s_i, r)` — reliability weight of source/analyst `s_i` in current regime `r` (from Auditor).
- `γ(c_i)` — correlation discount for items in the same evidence cluster `c_i`
  (e.g. `1/n_c` or `1/√n_c` **[DECISION]**), so one story repeated by five outlets is not five
  independent items.
- `d(Δt, h) = 0.5^(Δt/h)` — exponential decay by the item's half-life `h`.
- `τ` — global tempering factor fitted by the Auditor so probabilities are calibrated.

Challenges from the Skeptic reduce `w` for targeted items or increase dispersion (widen
intervals); they never increase confidence.

### 6.3 Distribution
Final return distribution per horizon = mixture of scenario-conditional distributions weighted by
`p_k`, then passed through the conformal calibration layer to produce quantiles and intervals.

### 6.4 Rate limiting
Per symbol, belief updates are published at most every `N` ms (configurable) unless the change
exceeds a materiality threshold (e.g. any scenario moves more than X percentage points).

### 6.5 No-edge conditions (any of)
- Max scenario probability below threshold (e.g. no scenario > 45%).
- Interval width beyond threshold for the horizon/regime.
- Unresolved high-severity challenge (e.g. data staleness).
- Insufficient reliable evidence (sum of effective weights below threshold).
- Model calibration for this regime/horizon currently failing Auditor checks.

## 7. Uncertainty model stack

| Layer | EOD | Intraday |
|---|---|---|
| Volatility | EWMA, GARCH-family | Realized vol with time-of-day seasonality |
| Regime | Gaussian HMM fit | Online forward filtering |
| Distribution | Quantile models per horizon; baselines (random walk, EWMA-normal) | Nowcast quantiles scaled by live vol |
| Calibration | Split conformal | Adaptive conformal updates **[VERIFY]** |
| Evaluation | Brier, log score, CRPS, coverage, width, reliability curves | Same, on intraday horizons |

Baselines are always computed; a model that cannot beat the baselines on calibration and sharpness
is not promoted.

## 8. Trading safety architecture

| Gate | Component | Can it be bypassed by an agent? |
|---|---|---|
| 1. Skeptic veto | Skeptic → `challenge.raised(block=true)` | No |
| 2. Hard risk limits | Risk Warden (code) | No |
| 3. Human approval | TradeProposalWorkflow waits for signal | No (except explicitly configured auto-mode, off by default) |
| 4. Kill switch | OMS global flag in Redis + DB | No |
| 5. Reconciliation | OMS job vs broker positions/orders | No — mismatch pauses trading |

Risk checks (TRD §12): max position size, max portfolio exposure, max sector exposure, max daily
loss, max orders per minute, F&O ban list, circuit limit proximity, liquidity (volume
participation), market status, price sanity band vs last trade, duplicate order detection.

## 9. Scaling tiers

| Tier | Universe | Changes |
|---|---|---|
| T1 | Watchlist (≈20–50) | Single ingestor connection, single stream-engine process, deep analysis for all |
| T2 | Nifty 50 | Same shape; deep analysis for watchlist + on demand |
| T3 | Nifty 500 | Multiple feed connections **[VERIFY]** limits; stream engine scaled by partitions; incremental screener; LLM priority queue (watchlist → material events → rest) with strict budget |

## 10. Deployment topology

Development: Docker Compose with all services and infra. Production (single host or small VM
cluster) can still use Compose initially; Kubernetes only when needed **[DECISION]**.

Processes: gateway, push, conversation, conductor, temporal-worker(s), tick-ingest,
stream-engine, ranking, sentinel, scouts, analysts, skeptic, narrator, quant-core,
belief-engine, auditor, oms; infra: redpanda, postgres(+timescaledb, pgvector), redis, minio,
temporal server, mlflow, dagster, prometheus, grafana, otel-collector, langfuse.

## 11. Observability

- Traces: OpenTelemetry context propagated through event headers (`traceparent`) so a tick or a
  news item can be traced to the screen.
- Metrics: per-service RED metrics, consumer lag, tick-to-screen latency histogram,
  event-to-belief latency, WS connections, conflation drops, LLM tokens/cost/latency, belief
  update rate, no-edge rate, calibration metrics.
- Logs: structured JSON with `correlation_id`, `symbol`, `snapshot_id`.
- Dashboards: Market-hours health, Real-time latency, Agents & LLM cost, Calibration, Trading.

## 12. Security

- Secrets in a secrets manager or encrypted env files (never in git).
- Broker tokens stored encrypted; daily re-login flow **[VERIFY]** token validity rules.
- Least-privilege service credentials per database schema.
- Portfolio data encrypted at rest; redacted from LLM prompts unless required.
- Full audit log for orders, approvals, kill switch and settings changes.

## 13. Failure modes

| Failure | Detection | Behaviour |
|---|---|---|
| Broker feed disconnect | Heartbeat gap | Reconnect with backoff; mark data stale in UI; backfill bars; belief engine flags staleness |
| Unofficial data source breaks | Health check / parse errors | Adapter circuit-breaker; evidence from that source stops; UI shows source down |
| LLM provider outage | Gateway errors | Fallback model route; if none, Fast/Deep tiers degrade; Instant tier unaffected |
| Consumer crash | Lag metric | Restart; resumes from committed offset; idempotency prevents duplicates |
| Belief engine state loss | Startup | Rebuild from ledger events + snapshots |
| Redis loss | Health | Rebuild hot state from TimescaleDB/ledger projections |
| Reconciliation mismatch | OMS job | Pause trading, alert, require manual resolution |
| Clock skew | NTP monitor | Alert; ingestion timestamps from broker where available |

## 14. Repository structure

```
stocksense/
├── README.md
├── docs/                         # this documentation set + adr/
├── packages/                     # shared Python packages
│   ├── schemas/                  # Pydantic event + API schemas, schema export
│   ├── domain/                   # core domain types: Evidence, Belief, Forecast, Order
│   ├── clock/                    # Clock abstraction: LiveClock, ReplayClock
│   ├── events/                   # producer/consumer wrappers, idempotency, tracing
│   ├── data_access/              # repositories for Postgres/Timescale/Redis/object store
│   ├── llm_client/               # client for the LLM gateway
│   ├── config/                   # typed settings
│   └── observability/            # logging, metrics, tracing setup
├── services/
│   ├── gateway/                  # FastAPI REST + SSE
│   ├── push/                     # WebSocket push gateway
│   ├── conversation/
│   ├── conductor/
│   ├── tick_ingest/
│   ├── stream_engine/
│   ├── ranking/
│   ├── sentinel/
│   ├── scouts/                   # news, filings, price, flow
│   ├── analysts/                 # technical, fundamental, event, regime
│   ├── skeptic/
│   ├── narrator/
│   ├── quant_core/
│   ├── belief_engine/
│   ├── auditor/
│   ├── llm_gateway/
│   └── oms/                      # risk warden, order state machine, brokers, reconciliation
├── workflows/                    # Temporal workflows + activities
├── pipelines/                    # Dagster jobs: training, backfills, evaluations
├── replay/                       # replay harness, datasets manifests, determinism checks
├── web/                          # minimal web client (later: full UI)
├── infra/
│   ├── compose/                  # docker-compose files per profile
│   ├── migrations/               # SQL migrations
│   ├── grafana/                  # dashboards
│   └── scripts/
└── tests/
    ├── unit/
    ├── integration/
    ├── replay/
    ├── property/
    ├── fault/
    └── load/
```
