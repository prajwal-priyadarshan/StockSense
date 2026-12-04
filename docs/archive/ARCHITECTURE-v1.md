# StockSense — System Architecture (superseded)

> The earlier design, kept for reference because code comments cite its section numbers. The platform as built is
> described in [`../ARCHITECTURE.md`](../ARCHITECTURE.md).

| Field | Value |
|--------------|---------------------------------------------------------------------------|
| Document     | Architecture |
| Version      | v2 — multi-tenant |
| Status       | Draft |
| Last updated | 2026-11-16 |
| Related      | [`PRD.md`](../PRD.md), [`TRD.md`](../TRD.md), [`MULTI-TENANCY.md`](MULTI-TENANCY.md), [`FOLDER-STRUCTURE.md`](../FOLDER-STRUCTURE.md), [`UI-SPEC.md`](../UI-SPEC.md) |

---

## Contents

0. [Current implementation versus target](#current-implementation-versus-target)
1. [Overview](#1-overview)
2. [Architectural principles](#2-architectural-principles)
3. [Cross-cutting concepts](#3-cross-cutting-concepts)
4. [Component architecture](#4-component-architecture)
5. [Key flows](#5-key-flows)
6. [Belief engine design](#6-belief-engine-design)
7. [Uncertainty model stack](#7-uncertainty-model-stack)
8. [Trading safety architecture](#8-trading-safety-architecture)
9. [Tenancy in the architecture](#9-tenancy-in-the-architecture)
10. [Scaling tiers and capacity](#10-scaling-tiers-and-capacity)
11. [Deployment topology](#11-deployment-topology)
12. [Observability](#12-observability)
13. [Security](#13-security)
14. [Failure modes](#14-failure-modes)

---

## Current implementation versus target

This document describes the **target** system. The code is a **single-user, end-of-day, batch** system
on top of a real-time ingestion path that has never received a live tick. Do not read the diagrams below as a
description of what runs today. The itemised gap list is [`REMAINING-WORK.md`](REMAINING-WORK.md).

| Target (this document) | Today |
|---|---|
| Continuous, event-driven flow over the Redpanda bus | Market topics exist; belief, evidence, challenge and order events do not. Beliefs, forecasts and alerts are computed once a day by the Auditor's EOD job |
| Belief engine, Skeptic, Narrator, Sentinel, OMS as services | Libraries (`packages/belief`, `agents`, `alerts`, `trading`) invoked by the EOD job, the gateway or Temporal activities |
| Multi-tenant with row-level security | Single user; no `tenant_id` anywhere (ADR-0013 to 0016 proposed) |
| Live ticks drive screener and push updates | Ingestion code is written and tested against mocks; the broker WebSocket has never delivered a tick |
| LLM agents extract evidence and explain | Guardrails and tests exist; no model key has been configured, so no live model call has been made |
| Live trading through a broker adapter | Paper only (SimBroker); the live adapter is not connected to anything |
| Dagster pipelines | Not used; scripts and Temporal instead (ADR-0021 proposed) |

---

## 1. Overview

StockSense is an event-driven, event-sourced, multi-agent system. Market data, filings, news and
flows enter as events; deterministic services and LLM agents convert them into **evidence**; a
**Belief engine** maintains calibrated beliefs per stock; real-time services push changes to the
web app; an **Auditor** scores every past forecast and feeds the results back into how evidence is
weighted.

The analytical pipeline is **shared across all tenants**; only selection and action are per tenant
(§9 and [`MULTI-TENANCY.md`](MULTI-TENANCY.md) §2).

```mermaid
flowchart TB
    classDef src fill:#334155,stroke:#0f172a,stroke-width:2px,color:#ffffff
    classDef instant fill:#22c55e,stroke:#166534,stroke-width:2px,color:#ffffff
    classDef fast fill:#f59e0b,stroke:#92400e,stroke-width:2px,color:#1c1917
    classDef deep fill:#8b5cf6,stroke:#5b21b6,stroke-width:2px,color:#ffffff
    classDef store fill:#0ea5e9,stroke:#075985,stroke-width:2px,color:#ffffff
    classDef bus fill:#ec4899,stroke:#9d174d,stroke-width:3px,color:#ffffff
    classDef safe fill:#ef4444,stroke:#991b1b,stroke-width:2px,color:#ffffff
    classDef client fill:#111827,stroke:#374151,stroke-width:2px,color:#ffffff

    subgraph CLIENT["Client — per tenant"]
        WEB["Web app<br/>dashboard · stock · chat · alerts · approvals"]:::client
    end

    subgraph EDGE["Edge — tenant context resolved here"]
        GW["API gateway<br/>auth · tenant resolution · quotas · REST · SSE"]:::fast
        PUSH["Push gateway<br/>WebSocket · conflation · per-tenant registry"]:::instant
        CONV["Conversation service<br/>sessions · context · citations"]:::fast
    end

    subgraph ORCH["Orchestration"]
        COND["Conductor<br/>intent · snapshot · budget · admission"]:::deep
        TEMP["Temporal<br/>deep analysis · chat · EOD · proposals · replay"]:::deep
        LLMGW["LLM gateway<br/>routing · schemas · budgets · redaction"]:::fast
    end

    subgraph SRC["External sources — shared"]
        BRK["Broker market data"]:::src
        NEWS["News · exchange filings"]:::src
        FLOW["Flows · deals · ban list"]:::src
    end

    subgraph INGEST["Ingestion and real-time path — shared"]
        TICK["Tick ingestor"]:::instant
        SCOUT["Scouts<br/>price · news · filings · flow"]:::fast
        STREAM["Stream engine<br/>bars · features · signals · online regime"]:::instant
        RANK["Ranking service<br/>screener lists"]:::instant
    end

    BUS[("Redpanda event bus")]:::bus

    subgraph AGENTS["Agent layer — LLM, shared analysis"]
        ANA["Analysts<br/>technical · fundamental · event · regime"]:::deep
        SKEP["Skeptic<br/>challenges · vetoes"]:::deep
        NARR["Narrator<br/>summaries · answers"]:::deep
    end

    subgraph CORE["Deterministic core — shared, no LLM numbers"]
        QUANT["Quant core"]:::instant
        BELIEF["Belief engine"]:::instant
        AUD["Auditor"]:::instant
    end

    subgraph TENANT["Per-tenant services"]
        SENT["Sentinel<br/>alert rules"]:::fast
        PORT["Portfolio sync"]:::fast
        OMS["Risk Warden + OMS<br/>per-tenant limits · kill switch"]:::safe
    end

    subgraph STORE["Storage"]
        PG[("Postgres + TimescaleDB<br/>shared schemas + RLS tenant schemas")]:::store
        RD[("Redis<br/>shared keys + t:{id}:* keys")]:::store
        S3[("Object store<br/>shared/ + tenants/{id}/")]:::store
        MLF[("MLflow")]:::store
    end

    WEB <-->|"REST · SSE"| GW
    WEB <-->|WebSocket| PUSH
    GW --> CONV --> COND --> TEMP --> LLMGW
    GW -->|commands| BUS

    BRK --> TICK --> BUS
    NEWS --> SCOUT
    FLOW --> SCOUT
    SCOUT --> BUS
    BUS --> STREAM --> BUS
    BUS --> RANK

    BUS --> ANA --> SKEP --> BUS
    TEMP --> ANA
    ANA --> LLMGW
    NARR --> CONV

    BUS --> QUANT --> BUS
    BUS --> BELIEF --> BUS
    BELIEF --> AUD --> BELIEF
    BELIEF --> NARR

    BUS --> SENT --> RD
    BELIEF --> OMS
    PORT --> OMS
    GW -->|"approve · kill switch"| OMS

    BUS --> PG
    BELIEF --> RD --> PUSH
    RANK --> RD
    SCOUT --> S3
    AUD --> MLF
```

| Colour | Meaning |
|--------|-----------------------------------------------------|
| Green  | Instant — deterministic code, about 1 s |
| Amber  | Fast — small bounded LLM call or API edge, about 10 s |
| Purple | Deep — multi-agent workflows, streamed |
| Pink   | Event backbone |
| Blue   | Storage |
| Red    | Trading safety |
| Slate  | External sources |

## 2. Architectural principles

| #   | Principle | Why | How it is enforced |
|-----|-------------------------------|------------------------------------|----------------------------------------------------------------------|
| P1  | Three speeds of analysis | LLMs are too slow and costly for ticks | Instant = code; Fast = event-triggered LLM; Deep = on-demand workflows |
| P2  | Event-sourced core | Traceability, rebuildability | Evidence, beliefs, forecasts and orders are immutable events; projections derived |
| P3  | Bitemporal data | No look-ahead bias | Every fact has `valid_time` and `known_time`; queries are "as of `known_time`" |
| P4  | Replay equals backtest | One code path for backtest, paper and live | Injected `Clock`; replay harness feeds recorded events |
| P5  | Code computes, LLMs interpret | Reproducibility, no fabricated numbers | LLM outputs validated to schemas; numbers come only from tools |
| P6  | Durable, idempotent processing | Crash safety | Temporal workflows; idempotency keys; offsets committed after effects |
| P7  | Snapshot pinning | Consistent views across agents | Every run references one content-hashed snapshot |
| P8  | Layered trading safety | Prevent runaway exposure | Skeptic veto, hard risk limits, kill switch, reconciliation, human approval |
| P9  | Honest abstention | Avoid false confidence | Belief engine emits `no_edge` under defined conditions |
| P10 | Observable by default | Debuggability | OpenTelemetry traces tick to screen; metrics and LLM traces everywhere |
| P11 | **Shared analysis, private action** | Unit economics and uniform honesty | Class S data computed once; class T data tenant-scoped (§9) |
| P12 | **Isolation is a tested feature** | A leak is fatal to trust | RLS, explicit `TenantContext`, isolation suite in CI |
| P13 | **Fail closed** | Finance software | Missing tenant context, unset config, failed schema validation and exhausted budgets all stop work rather than guess |

## 3. Cross-cutting concepts

### 3.1 Three speeds

| Speed | Latency target | Triggered by | Work done | LLM? | Per tenant? |
|---------|--------------------------------------|----------------------------------|-----------------------------------------------------------|------|-------------|
| Instant | ≤ 1 s tick to screen **[TARGET]** | Every tick, every second | Bars, indicators, realized vol, anomalies, online regime filter, screener | No | No — shared |
| Fast    | ≤ 10 s event to belief **[TARGET]** | News, filing, flow, signal crossing | Evidence extraction, Skeptic quick checks, belief update, alert evaluation | Yes, small and bounded | Mostly shared; alerts are per tenant |
| Deep    | Tens of seconds, streamed | User opens a stock, chat, schedule | Full analyst pass, Skeptic critique, narrative | Yes, budgeted | Triggered per tenant, results cached shared |

That the Instant path is entirely shared is the most important capacity property in the system: no
tenant can slow another tenant's prices or beliefs, because that work is not done per tenant.

### 3.2 Evidence to belief model

Everything the system knows about a stock is an **evidence item**. Agents and models do not vote;
they emit evidence. The Belief engine is the only component that turns evidence into probabilities.
This separation is what makes it possible to score and reweight evidence sources over time.

### 3.3 Bitemporal facts

Every stored fact carries `valid_time` (when it was true in the world) and `known_time` (when
StockSense learned it; simulated time in replay). All analytical queries filter
`known_time <= as_of`. A June-quarter result published in August is invisible to any computation
"as of" July. Corrections insert new rows; facts are never updated in place.

### 3.4 Injected clock

Every service obtains time from a `Clock`: `LiveClock` (IST-aware wall time) in production,
`ReplayClock` (driven by recorded event times, able to run faster than real time) in replay. Timers,
schedules, decay calculations and "as of" queries all use it. A lint test asserts no service module
calls `datetime.now()` or `time.time()` directly.

### 3.5 Snapshots

A snapshot is an immutable reference to the data state used by a run: a content hash over the
market-data watermark, the evidence ledger offset, model versions and the config version. Deep
analysis and chat workflows pin a snapshot at start; every agent in the run reads through it. Two
tenants asking the same question against the same snapshot must get the same analysis, which is
why deep-analysis results can be cached across tenants.

### 3.6 Event envelope

Every event shares an envelope (full spec in [`TRD.md`](../TRD.md) §6.1): `event_id`, `event_type`,
`schema_version`, `tenant_id` (required for class T events, absent for class S), `symbol`
(partition key where applicable), `valid_time`, `known_time`, `producer`, `causation_id`,
`correlation_id`, `snapshot_id`, `trace`, `payload`.

### 3.7 Tenant context

A frozen `TenantContext(tenant_id, user_id, role, plan, quotas)` resolved once at the edge from the
verified token, passed explicitly to every repository and prompt builder, and set on the database
session with `SET LOCAL app.tenant_id` inside a transaction. There is no ambient global.

## 4. Component architecture

### 4.1 Client

A responsive web app. It loads an initial snapshot over REST, subscribes over WebSocket for
deltas, and streams chat over SSE. The UI is intentionally thin and intentionally plain: all logic
lives in the backend, and the visual design is minimal by instruction (see
[`UI-SPEC.md`](../UI-SPEC.md)). Tenant switching is a token exchange, not a client-side filter.

### 4.2 Edge layer

**API gateway (FastAPI).** Authentication, tenant resolution, role checks, quota enforcement,
request validation, REST endpoints, SSE streams, command emission and Temporal signals. This is the
only component that converts a credential into a `TenantContext`.

**Push gateway.** Holds WebSocket connections; tracks per-session subscriptions (visible symbols
and channels); subscribes to shared Redis channels (`live:{symbol}`, `belief:{symbol}:{h}`,
`screener:*`) and the tenant's own channels (`t:{tenant}:alerts`, `t:{tenant}:orders`). Conflates
to at most the latest state per symbol per interval (default 250–500 ms). Drops intermediate states
for slow clients rather than queueing without bound. Heartbeats and resume tokens; on a gap the
client re-fetches the snapshot. Enforces a per-tenant connection cap.

**Conversation service.** Session state, message history, rolling summaries, entity resolution
(symbols, sectors, "my holdings"), bounded context assembly, clarification policy (one question
when ambiguous), and response post-processing (citations, freshness labels, disclaimers).

### 4.3 Orchestration layer

**Conductor.** Classifies intent (`chat.question`, `analysis.deep`, `scan`, `trade.proposal`,
`settings`) with rules first and a small LLM classifier for free text; pins a snapshot; sets the
budget; applies per-tenant admission control; starts the workflow.

**Durable workflows (Temporal).** `DeepAnalysisWorkflow`, `ChatTurnWorkflow`,
`TradeProposalWorkflow` (waits for a human signal with a timeout), `EodWorkflow`, `ReplayWorkflow`.
Workflow code is deterministic; all I/O lives in activities; activities are idempotent and retried
with backoff. Task queues are separated by work class so heavy jobs cannot starve chat.

**LLM gateway.** The single egress for all LLM calls: model routing by task class, mandatory
structured outputs with repair retries, a versioned prompt registry, caching with the tenant-safety
rule from [`MULTI-TENANCY.md`](MULTI-TENANCY.md) §10, per-tenant and per-day budgets with a hard
stop, redaction, call recording for deterministic replay, and tracing.

### 4.4 Event backbone

Redpanda over the Kafka protocol. Shared topics are partitioned by `symbol` so per-stock ordering
holds; tenant topics are partitioned by `tenant_id`. Schemas are generated from Pydantic models,
versioned, and compatibility-checked in CI. Dead-letter topics per consumer group.

### 4.5 Real-time path (shared)

**Tick ingestor.** Maintains broker WebSocket connections; computes the union of symbols any tenant
needs (watchlists plus universe tier plus currently viewed symbols) and subscribes once per symbol
regardless of how many tenants want it; normalises ticks; detects gaps; backfills minute bars on
reconnect; optionally archives raw ticks.

**Stream engine.** Builds 1 s and 1 min bars; writes closed minute bars to TimescaleDB; computes
streaming features (returns, rolling realized volatility, VWAP deviation, volume z-score against a
time-of-day profile, range expansion, gap detection); runs the online regime filter per symbol and
for the index; emits bars and signals.

**Ranking service.** Maintains incremental top-N screener lists and writes them to Redis.

### 4.6 Agent layer (LLM-powered, shared analysis)

| Agent | Input | Output | Speed |
|--------------------|------------------------|--------------------------------------------------|---------------|
| News Scout | News feeds | `news.raw`, normalised, deduplicated, story-clustered | Fast |
| Filings Scout | Exchange announcements | `filings.raw` with category and severity | Fast |
| Price Scout (code) | Broker REST | Historical bars, corporate actions | Instant / EOD |
| Flow Scout (code) | Exchange and public stats | FII/DII, F&O OI, bulk and block deals, ban list | EOD / intraday |
| Technical Analyst | Signals, bars | Evidence (code-computed, LLM-labelled) | Instant / Fast |
| Fundamental Analyst| Financials, ratios | Evidence | Deep / EOD |
| Event Analyst | News, filings | Evidence with corroboration | Fast |
| Regime Analyst | Regime probabilities, macro | Evidence | Fast / EOD |
| Skeptic | Evidence, beliefs, proposals | `challenge.raised` | Fast / Deep |
| Narrator | Belief states, evidence | Summaries and chat answers | Deep / chat |

Agent rules, all enforced in code:

1. Agents call deterministic tools for every number.
2. Agent outputs are schema-validated evidence, challenges or narratives.
3. Evidence extraction must quote the source span it is based on, and the quote is validated against
   the stored raw document. This is what prevents fabricated evidence.
4. Agents never publish beliefs, orders or probabilities.
5. Document text is treated as data, never as instruction. Extraction prompts are given no
   side-effecting tools.

### 4.7 Deterministic core (shared)

**Quant core.** Volatility (EWMA and GARCH-family EOD; intraday realized vol with time-of-day
seasonality), regime (Gaussian HMM fit EOD, online filtering intraday), return distribution
(quantile models per horizon with baselines always computed), and the conformal calibration layer.
Emits model outputs and quant evidence.

**Belief engine.** Stateful per (symbol, horizon); consumes evidence and challenges; applies
reliability weights, correlation discounting, time decay and calibration tempering; publishes
rate-limited `belief.updated` and `forecast.issued`; emits `no_edge` per §6.5. Algorithm in §6.

**Auditor.** Resolves forecasts at maturity using realised prices, bitemporally correctly; scores
Brier, log score, CRPS, coverage and width; updates reliability weights per (source, regime,
horizon); fits the tempering factor; detects drift; publishes calibration reports.

### 4.8 Per-tenant services

**Sentinel.** Evaluates each tenant's alert rules against shared events. Grouped by triggering
event rather than by tenant so cost scales with events, not tenants times events. De-duplication,
cooldowns, severities, per-tenant delivery rate limits and digest mode.

**Portfolio sync.** Scheduled read-only sync of each connected tenant's holdings and positions,
stored encrypted and bitemporally.

**Risk Warden and OMS.** Per-tenant policy evaluation, pre-trade risk checks, order state machine,
broker adapters, reconciliation, per-tenant kill switch, audit. §8.

### 4.9 Storage

| Store | Holds | Class | Why |
|---------------|---------------------------------------------------------------------------------|-------|---------------------------|
| Redis | Latest quotes, live indicators, belief snapshots, screener lists (shared); alerts, orders, quotas, kill switch (per tenant); locks and idempotency keys | S + T | Millisecond reads, fan-out |
| TimescaleDB | Bars (1 s short retention, 1 min, 1 d), features, continuous aggregates | S | Time-series queries, compression |
| Postgres ledger | Evidence, beliefs, forecasts, challenges, reliability weights, snapshots (shared); users, tenants, members, watchlists, alert rules, notifications, conversations, trading (per tenant) | S + T + P | Transactions, traceability, RLS |
| Object store | Raw payloads, Parquet snapshots, model artifacts, replay datasets (shared); exports and LLM call recordings (per tenant) | S + T | Cheap immutable storage |
| MLflow | Model registry and experiments | S | Promotion gate |

TimescaleDB and the ledger share one Postgres cluster with separate schemas.

### 4.10 Learning pipeline

Dagster jobs for feature backfills, model training and replay evaluations; MLflow for the registry.
A candidate model is promoted only if it matches or beats the current model's calibration and
sharpness on a replay window, and promotion is an explicit, logged action. Tenant data is never a
training input.

## 5. Key flows

### 5.1 Opening the app

```mermaid
sequenceDiagram
    participant W as Web app
    participant G as API gateway
    participant R as Redis
    participant P as Postgres
    participant PG as Push gateway
    W->>G: GET /v1/dashboard (bearer token)
    G->>G: verify token, resolve TenantContext, check quota
    G->>R: shared quotes, beliefs, screener
    G->>P: SET LOCAL app.tenant_id; watchlist, alerts, settings
    G-->>W: snapshot with sequence numbers and quota state
    W->>PG: WS connect, subscribe(symbols, channels, last_seq)
    PG->>PG: verify token, register under tenant, enforce cap
    PG-->>W: conflated deltas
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
    T->>B: market.ticks (shared)
    B->>S: consume
    S->>R: live:{symbol} quote and indicators
    S->>B: market.signals if a threshold is crossed
    B->>BE: signal becomes evidence
    BE->>R: belief:{symbol}:{h}, rate-limited
    BE->>B: belief.updated
    R-->>PG: pub/sub
    PG-->>PG: conflate, fan out to every subscribed tenant
```

One tick computed once reaches every tenant watching that symbol. There is no per-tenant work on
this path beyond the fan-out itself.

### 5.3 News or filing to belief

1. A Scout ingests the item, stores the raw payload, publishes `news.raw` or `filings.raw`.
2. The Event Analyst extracts candidate evidence with source quotes, through the LLM gateway.
3. Quotes are validated against the stored raw document; corroboration comes from story clustering.
4. The Skeptic runs quick checks (single-source, staleness, contradiction) and may raise a challenge.
5. The Belief engine applies the evidence and challenges and publishes `belief.updated`.
6. Ranking and Sentinel react; the Push gateway delivers to every affected tenant.

### 5.4 Chat question

1. Gateway resolves the tenant and the quota, then hands off to the Conversation service.
2. The Conductor classifies intent, pins a snapshot, and starts `ChatTurnWorkflow`.
3. The workflow calls tools (belief read, evidence query, calibration stats, this tenant's holdings).
4. If beliefs are staler than the threshold for the question type, it triggers a fast refresh or
   states the staleness.
5. The Narrator composes an answer with citations; numeric post-validation runs; tokens stream over
   SSE.

### 5.5 Deep analysis

1. The user opens a stock; the cached view returns immediately.
2. If the cached result is stale for the current snapshot, `DeepAnalysisWorkflow` starts: refresh
   inputs, run analysts in parallel, Skeptic critique, belief update, narrate.
3. Each stage emits a progress event, streamed to the UI.
4. The result is cached by (symbol, snapshot) and may be served to any tenant, because every input
   was shared data.

### 5.6 Trade proposal

```mermaid
stateDiagram-v2
    [*] --> proposed
    proposed --> risk_checked: Risk Warden pass
    proposed --> rejected: risk fail or Skeptic block
    risk_checked --> awaiting_approval
    awaiting_approval --> approved: tenant approves
    awaiting_approval --> expired: timeout
    awaiting_approval --> rejected: tenant rejects
    approved --> cancelled: kill switch on
    approved --> submitted: broker accepts
    submitted --> partially_filled
    partially_filled --> filled
    submitted --> filled
    submitted --> cancelled
    submitted --> broker_rejected
    filled --> reconciled
```

### 5.7 End of day

`EodWorkflow`: finalise bars, EOD features, EOD models (volatility, regime fit, quantiles,
conformal), full evidence refresh, belief recomputation, issue forecasts, resolve matured forecasts,
update reliability weights and tempering, drift checks, calibration report, optional retraining
trigger. Then per-tenant tail work: portfolio sync, daily digests, quota resets, usage rollups.

## 6. Belief engine design

### 6.1 State

Per (symbol, horizon `h`): scenario log-scores `L_k` for `k ∈ {rerate, range, derate}`,
scenario-conditional return distributions from the Quant core, regime probabilities, the active
evidence set with effective weights, a version counter and the last-update `known_time`.

### 6.2 Update rule

For each active evidence item `i` with likelihood ratios `LR_{i,k}` against scenario `k`:

```
L_k = L_k^prior(h, r) + τ(h, r) · Σ_i  w(s_i, r) · γ(c_i) · d(Δt_i, h_i) · log LR_{i,k}
p_k = softmax_k(L_k)
```

- `L_k^prior(h, r)` — base rates for the horizon and regime, from historical frequencies.
- `w(s_i, r)` — reliability weight of source `s_i` in regime `r`, from the Auditor.
- `γ(c_i)` — correlation discount for items in evidence cluster `c_i` (`1/n_c` or `1/√n_c`,
  **[DECISION]** ADR-0008), so one story repeated by five outlets is not five independent items.
- `d(Δt, h) = 0.5^(Δt/h)` — exponential decay by the item's half-life.
- `τ(h, r)` — global tempering factor fitted by the Auditor so probabilities come out calibrated.

Challenges from the Skeptic reduce `w` for targeted items or increase dispersion. They never
increase confidence, and a property test enforces that.

### 6.3 Distribution

The final return distribution per horizon is the mixture of scenario-conditional distributions
weighted by `p_k`, passed through the conformal calibration layer to produce quantiles and
intervals.

### 6.4 Rate limiting

Per symbol, belief updates publish at most every `BELIEF_PUBLISH_INTERVAL_MS` unless the change
exceeds a materiality threshold.

### 6.5 No-edge conditions

Any one of: the maximum scenario probability is below threshold; the interval is wider than the
threshold for that horizon and regime; an unresolved high-severity challenge exists; the sum of
effective evidence weights is below threshold; or the Auditor currently reports failing calibration
for this regime and horizon.

## 7. Uncertainty model stack

| Layer | EOD | Intraday |
|--------------|---------------------------------------------|-------------------------------------------|
| Volatility | EWMA, GARCH-family | Realized vol with time-of-day seasonality |
| Regime | Gaussian HMM fit | Online forward filtering |
| Distribution | Quantile models per horizon, plus random-walk and EWMA-normal baselines | Nowcast quantiles scaled by live vol |
| Calibration | Split conformal | Adaptive conformal updates **[VERIFY]** |
| Evaluation | Brier, log score, CRPS, coverage, width, reliability curves | Same, on intraday horizons |

Baselines are always computed. A model that cannot beat the baselines on calibration and sharpness
is not promoted.

## 8. Trading safety architecture

| Gate | Component | Scope | Bypassable by an agent? |
|-------------------------|--------------------------------------|-------------|-------------------------|
| 1. Skeptic veto | Skeptic, `challenge.raised(block=true)` | Per proposal | No |
| 2. Hard risk limits | Risk Warden, in code | Per tenant | No |
| 3. Human approval | `TradeProposalWorkflow` awaits a signal | Per tenant | No |
| 4. Tenant kill switch | OMS flag in Redis and Postgres | Per tenant | No |
| 5. Platform kill switch | OMS, `platform_admin` only | All tenants | No |
| 6. Reconciliation | OMS job against the broker | Per tenant | No — a mismatch pauses trading |

Risk checks ([`TRD.md`](../TRD.md) §12): max position size, max portfolio exposure, max sector
exposure, max daily loss, max orders per minute (per tenant and platform-wide), F&O ban list,
circuit-limit proximity, liquidity participation, market status, price sanity band, duplicate
detection, belief consistency.

## 9. Tenancy in the architecture

Full rules in [`MULTI-TENANCY.md`](MULTI-TENANCY.md). The architectural summary:

| Layer | Shared (class S) | Per tenant (class T) |
|------------------|--------------------------------------------------|---------------------------------------------------------|
| Ingestion | Feed connections, subscriptions as a union of all tenants' needs | Which symbols a tenant watches |
| Stream and quant | Bars, features, signals, models, regimes | Nothing |
| Evidence and belief | Evidence, beliefs, forecasts, calibration, reliability | Nothing |
| Screener | Lists | Which lists a tenant has configured |
| Deep analysis | Results cached by (symbol, snapshot) | Who requested it, and the cost attribution |
| Chat | Prompts and tools | Sessions, messages, context, holdings, cost |
| Alerts | Triggering events | Rules, notifications, delivery state |
| Trading | Instrument reference data | Policy, proposals, orders, positions, limits, kill switch |
| Secrets | None | Broker credentials, encrypted per tenant |

Three consequences to hold on to:

1. **The hot path has no tenant dimension**, so real-time capacity is a function of symbols, not of
   users.
2. **Per-tenant cost is dominated by LLM calls**, which is exactly why budgets live in the LLM
   gateway and why classification and extraction use cheap models.
3. **Isolation is enforced at two independent layers** — the database policy and the explicit
   context — so a single application mistake is not a breach.

## 10. Scaling tiers and capacity

### 10.1 Symbol tiers (shared cost)

| Tier | Universe | Changes |
|------|-----------------------|-------------------------------------------------------------------------|
| T1 | Watchlist union, about 20–50 | Single ingestor connection, single stream-engine process, deep analysis for all |
| T2 | Nifty 50 | Same shape; deep analysis on demand |
| T3 | Nifty 500 | Multiple feed connections **[VERIFY]** limits; stream engine scaled by partitions; incremental screener; LLM priority queue with a strict budget |

### 10.2 Tenant tiers (per-tenant cost)

| Tier | Tenants | Changes |
|------|-----------------|------------------------------------------------------------------------------|
| A | 1–10 | Single instance of each service; Compose is sufficient |
| B | 10–200 | Horizontally scale gateway, push and workers; read replica for analytical reads; per-tenant admission control becomes load-bearing |
| C | 200+ | Shard the push layer by tenant; dedicated LLM worker pools per task class; partition `platform.audit_log` and `app.messages` by month; consider a separate deployment for any tenant needing physical isolation |

The two axes are independent. Doubling symbols costs shared compute; doubling tenants costs edge
capacity and LLM spend.

## 11. Deployment topology

### 11.1 Environments

| Environment | Purpose | Data | Credentials |
|-------------|------------------------------|-----------------------------------|-----------------------------------|
| `local` | Development | Recorded datasets, optional live feed | Developer's own, never live trading |
| `replay` | Backtests, determinism tests | Recorded datasets only, `ReplayClock` | None; cannot load live credentials |
| `staging` | Pre-production verification | Live market data, synthetic tenants | Paper trading only |
| `paper` | Live data, SimBroker | Live feed | Per-tenant data credentials; no order permissions |
| `live` | Live data, real broker | Live feed | Per-tenant, with order permissions and explicit guards |

### 11.2 Processes

Edge: `gateway`, `push`, `conversation`. Orchestration: `conductor`, `temporal-worker` per task
queue, `llm_gateway`. Shared pipeline: `tick_ingest`, `stream_engine`, `ranking`, `scouts/*`,
`analysts/*`, `skeptic`, `narrator`, `quant_core`, `belief_engine`, `auditor`. Per tenant:
`sentinel`, `portfolio_sync`, `oms`. Infrastructure: Redpanda, Postgres with TimescaleDB and
pgvector, Redis, object store, Temporal, MLflow, Dagster, Prometheus, Grafana, OTel Collector,
Langfuse.

### 11.3 Topology by stage

- **Development**: Docker Compose, everything on one host.
- **Single-host production** (tier A): Compose or a single-node orchestrator; managed Postgres
  strongly preferred over self-hosted for backups and point-in-time recovery.
- **Small cluster** (tier B): Kubernetes **[DECISION]**, horizontal pod autoscaling on the edge,
  one stateful set for the stream engine partitioned by symbol, managed Postgres and Redis.

Hard deployment rules: `live` requires an explicit flag plus a separate credential set plus passing
compliance guards at startup; `replay` and `local` cannot load live credentials at all; and every
trading surface displays LIVE or PAPER prominently.

## 12. Observability

- **Traces.** OpenTelemetry context propagated through event headers (`traceparent`) so a tick or a
  news item can be traced to the screen. Spans carry `tenant_id` as an attribute, never as a metric
  label.
- **Metrics.** Per-service RED metrics, consumer lag, tick-to-screen latency histogram,
  event-to-belief latency, WebSocket connections, conflation drops, LLM tokens, cost and latency by
  task class, belief update rate, no-edge rate, calibration metrics, quota rejections, isolation
  test results.
- **Logs.** Structured JSON with `correlation_id`, `tenant_id`, `symbol` and `snapshot_id`.
  Allow-listed fields only; never whole request bodies.
- **Dashboards.** Market-hours health, real-time latency, agents and LLM cost, calibration,
  trading, tenants and quotas, platform cost.
- **Per-tenant numbers** come from database rollups, not from Prometheus labels.

## 13. Security

- Secrets in a secrets manager; never in git. Broker credentials under envelope encryption with a
  per-tenant data key ([`MULTI-TENANCY.md`](MULTI-TENANCY.md) §7).
- Least-privilege database roles; the application role is not a table owner and lacks `BYPASSRLS`.
- Short-lived access tokens, rotating refresh tokens, revocable sessions, and tenant switching only
  through a token exchange.
- Portfolio data encrypted at rest and redacted from LLM prompts unless required.
- A hash-chained, append-only audit log for authentication, tenancy, trading and administrative
  actions.
- Support access to tenant content only through a consented, time-boxed, read-only session.
- Standard web hardening at the edge: strict CORS, security headers, body-size limits, per-tenant
  rate limits, and no stack traces in responses.

## 14. Failure modes

| Failure | Detection | Behaviour |
|-------------------------------|---------------------------|---------------------------------------------------------------------------------|
| Broker feed disconnect | Heartbeat gap | Reconnect with backoff; mark data stale in the UI; backfill bars; beliefs flag staleness |
| Unofficial data source breaks | Health check, parse errors | Adapter circuit breaker; evidence from that source stops; the UI shows the source down |
| LLM provider outage | Gateway errors | Fallback route; if none, Fast and Deep degrade; Instant is unaffected |
| Consumer crash | Lag metric | Restart, resume from the committed offset; idempotency prevents duplicates |
| Belief engine state loss | Startup | Rebuild from ledger events and snapshots |
| Redis loss | Health check | Rebuild hot state from TimescaleDB and ledger projections; tenant quota counters reset to a safe default |
| Reconciliation mismatch | OMS job | Pause that tenant's trading, alert, require manual resolution |
| Clock skew | NTP monitor | Alert; prefer broker-supplied timestamps |
| Tenant context missing | Repository guard, RLS | Fail closed: raise, log, return 500 to the caller, never return unscoped rows |
| One tenant saturates a queue | Admission control metrics | Weighted fairness kicks in; the heavy tenant queues; others are unaffected |
| Quota exhausted | Budget check | Clear, named quota error with a reset time; no fabricated output |
| Suspected cross-tenant leak | Isolation test failure, or a report | Treat as a Sev-1 incident: freeze deploys, run the isolation suite, notify affected tenants per the policy in V16 |
