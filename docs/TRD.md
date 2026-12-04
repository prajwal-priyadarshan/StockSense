# StockSense — Technical Requirements Document (TRD)

| Field | Value |
|--------------|---------------------------------------------------------------------------|
| Document     | TRD |
| Version      | v2 — multi-tenant |
| Status       | Draft |
| Last updated | 2026-10-06 |
| Related      | [`PRD.md`](PRD.md), [`ARCHITECTURE-v1.md`](archive/ARCHITECTURE-v1.md), [`MULTI-TENANCY.md`](archive/MULTI-TENANCY.md), [`FOLDER-STRUCTURE.md`](FOLDER-STRUCTURE.md) |

This document is the technical contract. Where it conflicts with the architecture document, raise
an ADR and update both.

Notation: **[VERIFY]** a fact the author was not certain of, to be checked against a primary
source and recorded in §19. **[DECISION]** an open choice requiring an ADR. **[TARGET]** a design
goal, not a measurement.

---

## Contents

1. [Scope](#1-scope) · 2. [Technology stack](#2-technology-stack) · 3. [Non-functional requirements](#3-non-functional-requirements) · 4. [Environments and configuration](#4-environments-and-configuration) · 5. [Service specifications](#5-service-specifications) · 6. [Event specifications](#6-event-specifications) · 7. [API specifications](#7-api-specifications) · 8. [Data model](#8-data-model) · 9. [Model specifications](#9-model-specifications) · 10. [Belief engine algorithm](#10-belief-engine-algorithm) · 11. [Skeptic check catalogue](#11-skeptic-check-catalogue) · 12. [Risk Warden rules](#12-risk-warden-rules) · 13. [OMS state machine](#13-oms-state-machine) · 14. [Tenancy requirements](#14-tenancy-requirements) · 15. [Replay harness](#15-replay-harness) · 16. [Testing strategy](#16-testing-strategy) · 17. [Observability requirements](#17-observability-requirements) · 18. [ADR template](#18-adr-template) · 19. [Verification register](#19-verification-register)

---

## 1. Scope

Covers the backend of StockSense: services, events, data model, APIs, algorithms, tenancy,
non-functional requirements, testing and operations. The web client is covered by the API contract
it consumes and by [`UI-SPEC.md`](UI-SPEC.md).

## 2. Technology stack

Versions are pinned in ADR-0002 and in `uv.lock`, which is the source of truth for patch versions.

| Area | Choice | Notes |
|---------------------|--------------------------------------------------|-----------------------------------------------|
| Language | Python 3.11+ | Type hints everywhere; mypy strict |
| Packaging | uv workspace (ADR-0001) | Monorepo with shared packages |
| API | FastAPI + Uvicorn | REST, SSE |
| WebSocket | Starlette WebSockets in a dedicated ASGI app | Push gateway |
| Schemas | Pydantic v2 | Events, APIs, LLM structured outputs, settings |
| Event bus | Redpanda, Kafka protocol; `aiokafka` (ADR-0003) | Durable log |
| Workflows | Temporal, Python SDK **[VERIFY]** V9 | Durable workflows, signals, timers |
| Relational DB | PostgreSQL 16 | Ledger, projections, tenant data, RLS |
| Time series | TimescaleDB extension | Hypertables, compression, continuous aggregates |
| Vectors | pgvector **[VERIFY]** V11 | Semantic search over news and filings |
| Cache, pub/sub | Redis | Hot state, pub/sub, locks, quotas |
| Object store | MinIO in development, S3-compatible in production | Raw payloads, snapshots, artifacts, exports |
| Secrets | Secrets manager or KMS; operator master key when self-hosted | Per-tenant envelope encryption |
| ML tracking | MLflow | Registry and experiments |
| Pipelines | Dagster | Training, backfills, evaluations |
| Quant libraries | numpy, scipy, pandas, arch, hmmlearn, scikit-learn; LightGBM **[DECISION]** | Deterministic models |
| LLM gateway | LiteLLM or a thin custom gateway **[DECISION]** ADR-0006 | Routing, budgets, caching |
| Agents | PydanticAI (ADR-0005) | Inside Temporal activities |
| LLM observability | Langfuse | Traces, cost |
| Market data | Provider-neutral `packages/market_data` (ADR-0012); Angel One SmartAPI default, Kite Connect alternative | Data and, for Kite, orders |
| NSE auxiliary data | nselib, jugaad-data **[VERIFY]** V6, V17 | Flows, deals, ban lists |
| Observability | OpenTelemetry, Prometheus, Grafana, Loki (optional) | Traces, metrics, logs |
| Testing | pytest, Hypothesis, testcontainers, locust or k6 | Unit through load |
| Frontend | See [`UI-SPEC.md`](UI-SPEC.md) §3 **[DECISION]** | Minimal, thin client |
| Containers | Docker, Docker Compose; Kubernetes later **[DECISION]** | Development and production |
| CI | GitHub Actions | Lint, types, tests, schema compatibility, isolation suite |

## 3. Non-functional requirements

| ID | Requirement | Target |
|--------|------------------------------------------------------------|-------------------------------------|
| NFR-1 | Tick-to-screen latency, p95, market hours | ≤ 1 s **[TARGET]** |
| NFR-2 | Event-to-belief latency for news and filings, p95 | ≤ 10 s **[TARGET]** |
| NFR-3 | Dashboard snapshot API latency, p95 | ≤ 300 ms **[TARGET]** |
| NFR-4 | Chat first-token latency, p95 | ≤ 3 s **[TARGET]** |
| NFR-5 | Market-hours data availability | ≥ 99% of minutes **[TARGET]** |
| NFR-6 | Replay determinism | 100% identical outputs in deterministic mode |
| NFR-7 | Replay speed | ≥ 10× real time for EOD-granularity replays **[TARGET]** |
| NFR-8 | Durability | No committed event lost; the ledger is the source of truth |
| NFR-9 | Idempotency | Every consumer tolerates duplicate delivery |
| NFR-10 | Recoverability | Belief engine rebuild from the ledger within minutes for T1/T2 **[TARGET]** |
| NFR-11 | Cost | LLM spend within each tenant's budget and the platform budget; hard stop enforced |
| NFR-12 | Security | No secrets in the repository; broker tokens and portfolio data encrypted |
| NFR-13 | Observability | Every service exposes health, readiness, metrics, traces, structured logs |
| NFR-14 | **Tenant isolation** | Zero cross-tenant reads; the isolation suite passes on every commit |
| NFR-15 | **Noisy-neighbour fairness** | A tenant at 100% of quota must not raise another tenant's p95 API latency by more than 20% **[TARGET]** |
| NFR-16 | **Tenant onboarding** | Sign-up to a usable dashboard in under 60 s with no broker connection **[TARGET]** |
| NFR-17 | **Deletion** | Tenant data erased within the documented retention window, verified by a job |
| NFR-18 | **Availability** | Platform API monthly uptime target during market hours **[DECISION]**, measured and published internally |
| NFR-19 | **Backup and recovery** | Point-in-time recovery for Postgres; RPO and RTO **[DECISION]**; restore drill performed before launch |

## 4. Environments and configuration

| Environment | Purpose | Data | Live credentials |
|-------------|------------------------------|---------------------------------------|------------------|
| `local` | Development | Recorded datasets, optional live feed | Forbidden |
| `replay` | Backtests, determinism | Recorded datasets only, `ReplayClock` | Forbidden |
| `staging` | Pre-production | Live market data, synthetic tenants | Paper only |
| `paper` | Live data, SimBroker | Live feed | Data only |
| `live` | Live data, real broker | Live feed | Permitted with guards |

Configuration comes from typed settings (`packages/config`), environment variables, and a versioned
`config` table for runtime-tunable parameters. Every config change is a `config.changed` event so
replays reproduce the configuration in force at the time.

Platform settings (non-exhaustive): `ENV`, `CLOCK_MODE`, `REDPANDA_BROKERS`, `POSTGRES_DSN`,
`REDIS_URL`, `OBJECT_STORE_*`, `TEMPORAL_ADDRESS`, `MARKET_DATA_PROVIDER`, `UNIVERSE_TIER`,
`BELIEF_PUBLISH_INTERVAL_MS`, `PUSH_CONFLATION_MS`, `NO_EDGE_*`, `LLM_PLATFORM_DAILY_BUDGET`,
`TENANT_DEFAULT_PLAN`, `TENANT_DELETION_RETENTION_DAYS`, `KMS_KEY_ID`, `SUPPORT_SESSION_MAX_MINUTES`.

Per-tenant settings live in the database, never in environment variables: plan, quotas, trading
enablement, risk limits, notification preferences, broker connection references, data retention.

## 5. Service specifications

Each service MUST provide `/healthz`, `/readyz`, `/metrics`; structured logging; OTel tracing;
graceful shutdown (commit offsets after side effects); configuration via `packages/config`. Each
service that touches class T data MUST accept an explicit `TenantContext` and MUST fail closed if
it is absent.

### 5.1 API gateway (`services/gateway`)

| Aspect | Spec |
|---|---|
| Responsibility | Authentication, tenant resolution, authorisation, quotas, REST, SSE, command emission, Temporal signals |
| Inputs | HTTP requests with a bearer token |
| Outputs | Responses; events `analysis.requested`, `approval.given`, `approval.rejected`, `killswitch.toggled`, `alert_rule.changed`, `watchlist.changed`, all carrying `tenant_id` |
| State | Stateless; sessions in Postgres and Redis |
| Reads | Redis (hot shared state), Postgres (tenant data via RLS) |
| Scaling | Horizontal |
| Failure | Degrades to cached shared data with staleness flags; never degrades tenant isolation |

### 5.2 Push gateway (`services/push`)

| Aspect | Spec |
|---|---|
| Responsibility | WebSocket sessions, subscriptions, conflation, delivery |
| Inputs | Redis pub/sub: shared `live:*`, `belief:*`, `screener:*`; tenant `t:{tenant}:alerts`, `t:{tenant}:orders`, `t:{tenant}:progress:{run}` |
| Outputs | WebSocket messages (§7.3) |
| State | In-memory session registry keyed by tenant, with per-connection latest-state buffers |
| Limits | Per-tenant connection cap; per-connection subscription cap |
| Scaling | Horizontal with a shared subscription registry in Redis; shard by tenant at tier C |
| Failure | Client reconnects with `last_seq`; on a gap the client re-fetches the snapshot |

### 5.3 Conversation service (`services/conversation`)

| Aspect | Spec |
|---|---|
| Responsibility | Sessions, history, context assembly, clarification, citation post-processing |
| State | `app.conversations`, `app.messages` (class T), rolling summaries |
| Rules | Maximum context budget; holdings included only when the question references the portfolio; one clarifying question when ambiguous |

### 5.4 Conductor (`services/conductor`)

| Aspect | Spec |
|---|---|
| Responsibility | Intent classification, workflow selection, snapshot pinning, budget assignment, per-tenant admission control |
| Intents | `chat.question`, `analysis.deep`, `scan`, `trade.proposal`, `settings` |
| Method | Rules first; a schema-constrained LLM classifier for free text |
| Outputs | Workflow starts with `tenant_id`, `snapshot_id`, `budget_key` |

### 5.5 LLM gateway (`services/llm_gateway`)

| Aspect | Spec |
|---|---|
| Responsibility | Single egress for LLM calls |
| Features | Task-class routing, structured-output validation, bounded repair retries, fallback models, versioned prompt registry, cache, per-tenant and platform budgets, redaction, recording, tracing |
| Request fields | `tenant_id`, `task_class`, `prompt_id`, `prompt_version`, `inputs`, `output_schema`, `budget_key`, `snapshot_id`, `needs_portfolio` |
| Response fields | `output`, `model`, `tokens_in`, `tokens_out`, `cost`, `latency_ms`, `cache_hit`, `prompt_version` |
| Hard rules | Reject outputs failing schema after retries; refuse when a budget is exhausted; refuse a request whose inputs contain more than one `tenant_id`; never share a cache entry for a tenant-input task |

### 5.6 Tick ingestor (`services/tick_ingest`)

| Aspect | Spec |
|---|---|
| Responsibility | Broker WebSocket connections, subscription union, normalisation, gap detection, backfill |
| Inputs | Broker feed; `watchlist.changed` from any tenant; `view.subscriptions` |
| Outputs | `market.ticks`, `market.gap.detected`; optional raw tick archive |
| Subscription rule | Subscribe to the **union** of symbols needed by all active tenants plus the universe tier; one subscription per symbol regardless of tenant count; unsubscribe when the last interested tenant drops it |
| Limits | **[VERIFY]** instruments per connection and connections per key, per provider |
| Failure | Exponential backoff reconnect; `status:feed` staleness flag |

### 5.7 Stream engine (`services/stream_engine`)

| Aspect | Spec |
|---|---|
| Responsibility | Bars, streaming features, online regime filter, signals |
| Outputs | `market.bars.1s` (short retention), `market.bars.1m`, `market.signals`; Redis `live:{symbol}` |
| State | Per-symbol rolling windows, restored from TimescaleDB on start |
| Partitioning | By symbol |
| Correctness | Bars closed by event time via the `Clock`; late ticks within a grace window amend the bar |

### 5.8 Ranking service (`services/ranking`)

| Aspect | Spec |
|---|---|
| Lists | `belief_shift_15m`, `regime_unusual_activity`, `evidence_trend_conflict`, `strongest_calibrated_setups`, `no_edge_universe` |
| Outputs | Redis sorted sets `screener:{list}`; `screener.updated` |
| Method | Incremental score updates with a periodic full recompute |
| Tenancy | Lists are shared; a tenant's view is filtered to symbols they are entitled to see |

### 5.9 Sentinel (`services/sentinel`)

| Aspect | Spec |
|---|---|
| Inputs | `belief.updated`, `market.signals`, `evidence.created`, `challenge.raised`, `alert_rule.changed` |
| Outputs | `alert.triggered`; `app.notifications`; Redis `t:{tenant}:alerts` |
| Rule DSL | Declarative JSON: `{scope, condition, threshold, horizon, cooldown, severity}` |
| Evaluation | Rules indexed by trigger so cost scales with events, not tenants times events |
| Guarantees | Dedup key per (tenant, rule, symbol, window); cooldowns; per-tenant delivery rate limit with digest fallback |

### 5.10 Scouts (`services/scouts`)

| Scout | Source | Output | Cadence |
|-------|--------------------------------------|----------------------------|------------------------|
| Price | Broker REST historical, corporate actions | `market.bars.1d`, `corp.actions` | EOD and on demand |
| Filings | Exchange announcements **[VERIFY]** | `filings.raw` | Configurable poll |
| News | Configured feeds **[VERIFY]** V7, V17 | `news.raw` | Poll or stream |
| Flow | FII/DII, F&O OI, bulk and block deals, ban list **[VERIFY]** V6 | `flows.raw` | EOD, intraday where available |
| Portfolio | Each connected tenant's broker | `portfolio.synced` (class T) | Schedule and on demand |

Every scout stores the raw payload to the object store before publishing, deduplicates by content
hash, and implements the adapter interface with health and a circuit breaker.

### 5.11 Analysts (`services/analysts`)

| Analyst | Method | Output |
|-------------|--------------------------------------------------|---------------------------------------|
| Technical | Code computes signals; optional LLM labels context | `evidence.created` (`source=technical.*`) |
| Fundamental | Code computes ratios and changes; LLM interprets | `evidence.created` (`source=fundamental.*`) |
| Event | LLM extraction from news and filings with source quotes | `evidence.created` (`source=event.*`) |
| Regime | Code regime probabilities plus LLM macro context | `evidence.created` (`source=regime.*`) |

Validation: quoted spans must match the stored raw text after normalisation, and likelihood ratios
for LLM-derived evidence come from calibrated mapping tables by (category, severity), never from
free LLM numbers.

### 5.12 Skeptic (`services/skeptic`)

Check catalogue in §11. Emits
`challenge.raised {target, type, severity, effect: downweight|widen|block, rationale}`.

### 5.13 Narrator (`services/narrator`)

Composes summaries and answers from tool outputs only. Every numeric token in the output must
appear in the tool results, verified by post-validation. Adds freshness and citations.

### 5.14 Quant core (`services/quant_core`)

Model endpoints and batch jobs (§9). Emits `model.output` and `evidence.created`
(`source=quant.*`). Loads models by registry alias (`production`, `candidate`).

### 5.15 Belief engine (`services/belief_engine`)

Algorithm in §10. Inputs `evidence.created`, `challenge.raised`, `model.output`,
`reliability.updated`, `config.changed`. Outputs `belief.updated`, `forecast.issued`; Redis
`belief:{symbol}:{h}`; projection `belief_state_current`. Entirely class S; it has no tenant
dimension and must never receive a `tenant_id`.

### 5.16 Auditor (`services/auditor`)

Resolves `forecast.issued` at maturity; emits `forecast.resolved`, `reliability.updated`,
`calibration.report`, `drift.detected`. Fits the tempering factor.

### 5.17 OMS (`services/oms`)

Risk Warden (§12), order state machine (§13), broker adapters (`SimBroker`, `KiteBroker`),
reconciliation, per-tenant and platform kill switches, audit log. Every entity carries `tenant_id`.

### 5.18 Tenant service (`services/tenant`)

| Aspect | Spec |
|---|---|
| Responsibility | Tenants, users, members, sessions, plans, quotas, broker connections, support sessions, export and deletion jobs |
| Outputs | `tenant.created`, `tenant.suspended`, `tenant.deleted`, `member.changed`, `broker.connected`, `broker.disconnected`, `support_session.*` |
| Secrets | Owns the envelope-encryption path; the only component permitted to decrypt a tenant data key |
| Hard rules | Tenant creation is one transaction; deletion is verified by a job; no endpoint returns credential material |

### 5.19 Usage service (`services/usage`)

| Aspect | Spec |
|---|---|
| Responsibility | Metering, quota state, daily rollups, cost attribution |
| Inputs | Usage events from the gateway, push, LLM gateway and Temporal |
| Outputs | `platform.usage_*` rows; `quota.exceeded` events; Redis quota counters |
| Rules | Counters are authoritative in Redis for the current window and reconciled to Postgres on rollup; a Redis loss resets counters to a safe default and logs it |

## 6. Event specifications

### 6.1 Envelope

| Field | Type | Notes |
|------------------|-------------------|--------------------------------------------------------|
| `event_id` | UUIDv7 | Time-ordered, globally unique; the idempotency key |
| `event_type` | string | For example `evidence.created` |
| `schema_version` | int | Incremented on a breaking change |
| `tenant_id` | UUID? | **Required for class T events, absent for class S**; a consumer must reject a class T event without it |
| `symbol` | string? | Partition key for per-symbol topics |
| `valid_time` | timestamptz | When it was true in the world |
| `known_time` | timestamptz | When StockSense learned it, from the `Clock` |
| `producer` | string | Service name and version |
| `causation_id` | UUID? | The event that caused this one |
| `correlation_id` | UUID | Groups a workflow or run |
| `snapshot_id` | string? | Pinned snapshot, where applicable |
| `trace` | map | W3C `traceparent` |
| `payload` | object | Type-specific |

### 6.2 Payloads (key fields)

- **`market.ticks`**: `instrument_token`, `ltp`, `volume`, `bid`, `ask`, `exchange_ts`, `recv_ts`.
- **`market.bars.{1s,1m,1d}`**: `open`, `high`, `low`, `close`, `volume`, `vwap`, `trades`, `bar_start`, `bar_end`, `is_final`.
- **`market.signals`**: `signal_type`, `value`, `threshold`, `window`, `z_score`.
- **`news.raw` / `filings.raw`**: `source`, `url`, `title`, `published_at`, `content_hash`, `raw_ref`, `symbols[]`, `category`, `story_cluster_id`.
- **`flows.raw`**: `flow_type`, `values`, `as_of_date`.
- **`evidence.created`**: `evidence_id`, `symbol`, `source`, `analyst`, `claim`, `direction` (−1..1), `horizons[]`, `lr_by_scenario{}`, `strength_bucket`, `corroboration`, `cluster_id`, `half_life`, `falsifier`, `quotes[]`, `raw_refs[]`, `model_version`, `prompt_version`.
- **`challenge.raised`**: `challenge_id`, `target_type`, `target_id`, `check`, `severity`, `effect`, `rationale`, `resolved`.
- **`belief.updated`**: `symbol`, `horizon`, `version`, `scenario_probs{}`, `quantiles{q05..q95}`, `regime_probs{}`, `confidence`, `no_edge`, `no_edge_reasons[]`, `evidence_ids[]`, `challenge_ids[]`, `model_versions{}`.
- **`forecast.issued`**: `forecast_id`, `belief_version`, `symbol`, `horizon`, `issue_known_time`, `maturity_time`, `scenario_probs`, `quantiles`, `baseline_quantiles`.
- **`forecast.resolved`**: `forecast_id`, `realised_return`, `realised_scenario`, `brier`, `log_score`, `crps`, `covered_50`, `covered_80`, `covered_90`, `width_80`.
- **`reliability.updated`**: `source`, `regime`, `horizon`, `weight`, `weight_sd`, `n_obs`.
- **`alert.triggered`** (T): `tenant_id`, `alert_id`, `rule_id`, `symbol`, `severity`, `summary`, `cause_event_ids[]`.
- **`order.*`** (T): `tenant_id`, `order_id`, `proposal_id`, `symbol`, `side`, `qty`, `order_type`, `limit_price`, `state`, `broker_order_id`, `reason`, `risk_results[]`.
- **`proposal.created`** (T): `tenant_id`, `proposal_id`, `symbol`, `side`, `qty`, `rationale`, `belief_version`, `evidence_ids[]`, `challenge_ids[]`, `expected_range`.
- **`tenant.*`** (P): `tenant_id`, `actor`, `action`, `details`.
- **`quota.exceeded`** (T): `tenant_id`, `dimension`, `limit`, `observed`, `resets_at`.
- **`config.changed`** (P): `key`, `old`, `new`, `actor`.

### 6.3 Topics

| Topic | Class | Partition key | Retention **[DECISION]** |
|---|---|---|---|
| `market.ticks` | S | symbol | Hours to days, archived to the object store |
| `market.bars.1s` | S | symbol | Hours |
| `market.bars.1m`, `.1d` | S | symbol | Weeks; TimescaleDB is the long-term store |
| `market.signals` | S | symbol | Weeks |
| `news.raw`, `filings.raw`, `flows.raw` | S | symbol or none | Weeks; raw payloads in the object store |
| `evidence.created`, `challenge.raised`, `belief.updated`, `forecast.*`, `reliability.updated` | S | symbol | Long; also persisted to the ledger |
| `alert.triggered`, `order.*`, `proposal.*`, `killswitch.toggled`, `watchlist.changed`, `quota.exceeded`, `portfolio.synced` | T | tenant_id | Weeks to long |
| `tenant.*`, `config.changed` | P | tenant_id or none | Long |
| `*.dlq` | — | — | Long |

### 6.4 Schema evolution

Additive changes keep the same `schema_version`; breaking changes increment it and dual-publish
during migration. CI runs compatibility checks against the schema export in `packages/schemas`.

## 7. API specifications

### 7.1 REST, prefix `/v1`

Account level — a token without `tid` may call these:

| Method | Path | Purpose |
|--------|------------------------------|-------------------------------------------|
| POST | `/auth/register` | Create a user and their first tenant |
| POST | `/auth/login` | Issue access and refresh tokens |
| POST | `/auth/refresh` | Rotate the refresh token |
| POST | `/auth/logout` | Revoke the session |
| GET | `/me` | The user and their tenant memberships |
| GET | `/me/tenants` | List tenants the user belongs to |
| POST | `/me/tenants` | Create a tenant |
| POST | `/me/tenants/{id}/token` | Exchange for a token scoped to that tenant |

Tenant level — all require `tid` and a sufficient role:

| Method | Path | Purpose | Min role |
|--------|------------------------------------|------------------------------------------------------|----------|
| GET | `/tenant` | Workspace, plan, quota state | member |
| PATCH | `/tenant` | Rename, settings | owner |
| GET/POST/DELETE | `/tenant/members` | Manage members and roles | owner |
| GET/POST/DELETE | `/tenant/broker-connections` | Connect and disconnect a broker | owner |
| GET | `/tenant/usage` | Usage and cost for the period | owner |
| GET | `/tenant/audit` | Audit entries affecting this tenant | owner |
| POST | `/tenant/export` | Start a data export | owner |
| POST | `/tenant/delete` | Request deletion | owner |
| GET | `/dashboard` | Snapshot: market status, watchlist quotes and belief summaries, screener, unread alerts, `seq` | member |
| GET | `/stocks/{symbol}` | Quote, beliefs per horizon, regime, evidence, challenges, track record | member |
| GET | `/stocks/{symbol}/evidence` | Paginated evidence with filters | member |
| GET | `/evidence/{id}` | Evidence detail with quotes and raw references | member |
| GET | `/stocks/{symbol}/forecasts` | Historical forecasts and resolutions | member |
| GET | `/calibration` | Calibration by horizon, regime and source | member |
| POST | `/analysis/{symbol}` | Request deep analysis, returns `run_id` | member |
| GET | `/analysis/runs/{run_id}` | Run status and result | member |
| GET | `/analysis/runs/{run_id}/stream` | SSE progress | member |
| POST | `/chat/sessions` | Create a session | member |
| POST | `/chat/sessions/{id}/messages` | Send a message, SSE answer stream | member |
| GET/PUT | `/watchlist` | Manage the watchlist | member |
| GET/POST/PUT/DELETE | `/alerts/rules` | Alert rule CRUD | member |
| GET | `/alerts` | Notifications; `POST /alerts/{id}/read` | member |
| GET | `/proposals` | Trade proposals | trader |
| POST | `/proposals/{id}/approve` or `/reject` | Signal the workflow | trader |
| GET | `/orders`, `/orders/{id}` | Orders with state history | trader |
| POST | `/killswitch` | Toggle this tenant's kill switch, requires re-auth | trader |
| GET | `/portfolio` | Holdings and positions snapshot | trader |
| GET | `/system/status` | Feed status, source health, market status | member |

Platform level — `platform_admin` or `platform_support`, served on a separate route prefix
`/admin/v1` and ideally a separate network path:

| Method | Path | Purpose |
|--------|------------------------------|--------------------------------------|
| GET | `/tenants` | List tenants with plan, status, usage |
| POST | `/tenants/{id}/suspend` | Suspend with a reason |
| POST | `/tenants/{id}/unsuspend` | Restore |
| POST | `/tenants/{id}/quota` | Override a quota, audited |
| POST | `/support-sessions` | Request a consented support session |
| POST | `/killswitch/platform` | Halt all trading |
| GET | `/health/detail` | Deep health and dependency status |

Conventions: cursor pagination (`?cursor=&limit=`), `ETag` on snapshot endpoints, `Idempotency-Key`
required on every POST that causes an effect, RFC 7807 problem responses, and `404` rather than
`403` for objects belonging to another tenant.

### 7.2 SSE

Event types: `token`, `citation`, `stage`, `quota`, `error`, `done`.

### 7.3 WebSocket protocol

Client to server: `subscribe {channels, last_seq?}`, `unsubscribe {channels}`, `ping`. Channels may
name shared streams (`live:INFY`, `belief:INFY:5d`, `screener:*`) and the implicit tenant streams
`alerts` and `orders`, which resolve from the token, never from a client-supplied tenant ID.

Server to client, all carrying `seq` and `ts`: `quote`, `belief`, `screener`, `alert`, `order`,
`status`, `quota`, `resync_required`.

## 8. Data model

### 8.1 Schemas

| Schema | Class | Tables |
|--------------|-------|--------------------------------------------------------------------------------------|
| `market` | S | `bars_1s`, `bars_1m`, `bars_1d`, `features_1m`, `features_1d`, `corp_actions`, `instruments`, `universes` |
| `ledger` | S | `events`, `evidence`, `challenges`, `belief_versions`, `forecasts`, `forecast_resolutions`, `reliability_weights`, `lr_tables`, `priors`, `snapshots`, `config_versions` |
| `projection` | S | `belief_state_current`, `evidence_active`, `screener_lists`, `calibration_current` |
| `docs` | S | `documents`, `document_chunks` (with `embedding vector`) |
| `platform` | P | `tenants`, `users`, `plans`, `audit_log`, `usage_llm`, `usage_metered`, `support_sessions`, `incidents` |
| `tenant` | T | `members`, `sessions`, `broker_connections`, `data_keys`, `quota_overrides` |
| `app` | T | `watchlists`, `watchlist_items`, `alert_rules`, `notifications`, `conversations`, `messages`, `settings`, `analysis_runs` |
| `trading` | T | `policies`, `proposals`, `orders`, `order_transitions`, `fills`, `positions_snapshot`, `reconciliations`, `killswitch_log` |

Every table in `tenant`, `app` and `trading` has `tenant_id uuid NOT NULL` with RLS enabled,
forced, and a policy carrying both `USING` and `WITH CHECK`. Every migration records the class of
each table it creates.

### 8.2 Bitemporal columns

All fact tables include `valid_time` and `known_time`; queries filter `known_time <= :as_of`.
Corrections insert new rows and never update facts in place.

### 8.3 Key tables (selected columns)

- `platform.tenants(tenant_id PK, name, slug UNIQUE, plan_id FK, status, created_at, suspended_at, suspension_reason, deletion_requested_at, data_key_id)`
- `platform.users(user_id PK, email UNIQUE, password_hash, email_verified_at, created_at, status)`
- `tenant.members(tenant_id, user_id, role, invited_by, joined_at, PK(tenant_id, user_id))`
- `tenant.broker_connections(tenant_id, connection_id PK, provider, scope, credentials_ciphertext, data_key_id, key_version, status, connected_at, last_used_at)`
- `platform.audit_log(id PK, tenant_id, actor_id, actor_type, action, target_type, target_id, before jsonb, after jsonb, request_id, ip, prev_hash, hash, created_at)`
- `platform.usage_llm(id PK, tenant_id, task_class, model, prompt_version, tokens_in, tokens_out, cost, cache_hit, created_at)`
- `ledger.evidence(evidence_id PK, symbol, source, analyst, claim, direction, horizons, lr_by_scenario jsonb, cluster_id, corroboration, half_life, falsifier, quotes jsonb, raw_refs jsonb, valid_time, known_time, model_version, prompt_version, correlation_id)`
- `ledger.belief_versions(symbol, horizon, version, scenario_probs jsonb, quantiles jsonb, regime_probs jsonb, confidence, no_edge, no_edge_reasons, evidence_ids, challenge_ids, known_time, PK(symbol, horizon, version))`
- `ledger.forecasts(forecast_id PK, symbol, horizon, belief_version, issue_known_time, maturity_time, scenario_probs, quantiles, baseline_quantiles)`
- `ledger.forecast_resolutions(forecast_id PK FK, realised_return, realised_scenario, brier, log_score, crps, covered_50, covered_80, covered_90, width_80, resolved_known_time)`
- `ledger.reliability_weights(source, regime, horizon, weight, weight_sd, n_obs, known_time)`
- `trading.orders(tenant_id, order_id PK, proposal_id, symbol, side, qty, order_type, limit_price, state, broker_order_id, created_known_time)` plus `trading.order_transitions(tenant_id, order_id, from_state, to_state, reason, actor, known_time)`

### 8.4 Indexing and retention

- Hypertables on bars and features partitioned by time; compression after N days **[DECISION]**.
- Continuous aggregates: 5 m, 15 m and 1 h from `bars_1m`.
- `ledger.events` partitioned by month, indexed on `(symbol, known_time)`.
- Class T indexes lead with `tenant_id`.
- `app.messages` and `platform.audit_log` partitioned by month at tier C.
- pgvector index on `docs.document_chunks.embedding` **[VERIFY]** V11.
- Per-tenant retention for conversations, notifications and analysis runs, configurable per plan.

### 8.5 Redis keys

| Key | Class | Type | Content |
|---|---|---|---|
| `live:{symbol}` | S | hash, pub/sub | Latest quote and live indicators |
| `belief:{symbol}:{h}` | S | hash, pub/sub | Current belief snapshot |
| `screener:{list}` | S | sorted set | Ranked symbols |
| `status:feed`, `status:market`, `status:source:{name}` | S | string, hash | Health |
| `killswitch:platform` | P | string | `on` or `off` |
| `t:{tenant}:alerts` | T | pub/sub | Alert delivery |
| `t:{tenant}:orders` | T | pub/sub | Order updates |
| `t:{tenant}:killswitch` | T | string | `on` or `off` |
| `t:{tenant}:quota:{dim}:{window}` | T | counter | Quota usage |
| `t:{tenant}:ws` | T | set | Active connections |
| `idem:{consumer}:{event_id}` | — | string with TTL | Idempotency |
| `lock:{name}` | — | string with TTL | Distributed lock |

## 9. Model specifications

### 9.1 Horizons and scenarios

Default horizons: intraday nowcast to close, 1 d, 5 d, 20 d **[DECISION]** ADR-0007. Scenarios per
horizon are defined by thresholds on forward return relative to volatility-scaled bands: `rerate`
if the return exceeds `+k·σ_h`, `derate` if below `−k·σ_h`, otherwise `range`, with `k`
configurable.

### 9.2 Volatility

EOD: EWMA with configurable λ, and GARCH(1,1)-family via `arch`. Intraday: realized volatility from
1-minute returns with a time-of-day seasonal profile.

### 9.3 Regime

Gaussian HMM with 2–4 states on returns and volatility features, fit on a rolling window at EOD,
with online forward filtering intraday. States are relabelled calm, trending or stressed by
ascending volatility so labels are stable across refits.

### 9.4 Return distribution

Baselines: random walk (empirical) and EWMA-normal, always computed. Primary: quantile
gradient-boosting models per horizon (q05 to q95) on point-in-time features **[DECISION]** on the
library. Scenario-conditional components are derived by conditioning quantile outputs on scenario
bands.

### 9.5 Conformal calibration

EOD: split conformal on a rolling calibration window per horizon and regime. Intraday: adaptive
conformal updates of the miscoverage level **[VERIFY]** V13.

### 9.6 Evaluation metrics

| Metric | Definition |
|-----------|--------------------------------------------------------|
| Brier | Mean over forecasts of `Σ_k (p_k − 1[k realised])²` |
| Log score | Mean of `−log p_realised` |
| CRPS | From quantiles **[VERIFY]** V12 |
| Coverage_x | Share of realised returns inside the x% interval |
| Width_x | Mean width of the x% interval, a sharpness measure |
| ECE | Expected calibration error over probability bins |
| PIT | Probability integral transform histogram uniformity |

### 9.7 Promotion gate

A candidate is promoted only if, on the same replay window: coverage is within tolerance of
nominal, CRPS is no worse than current, ECE is no worse than current plus ε, and no regime shows a
coverage breach.

## 10. Belief engine algorithm

1. On `evidence.created`: validate, attach the cluster, compute the effective weight
   `ω_i = w(s_i, r) · γ(c_i) · d(Δt_i, h_i)`.
2. `L_k = L_k^prior(h, r) + τ(h, r) · Σ_i ω_i · log LR_{i,k}`, then `p = softmax(L)`.
3. Build the mixture distribution from scenario-conditional components and apply the conformal
   adjustment to get quantiles.
4. Apply challenges: `downweight` multiplies the target `ω`, `widen` inflates the quantile spread,
   `block` marks the belief not actionable.
5. Evaluate the no-edge conditions.
6. Publish if the materiality threshold is exceeded or the publish interval has elapsed.
7. On a periodic tick, re-apply decay to all active evidence even with no new input.
8. In deterministic mode, process evidence in `(known_time, event_id)` order with fixed-order
   floating-point operations; outputs must be identical across replays.

Reliability weights are per (source, regime, horizon): Bayesian shrinkage of the source's
incremental log-score improvement over baseline toward a prior mean, with `weight_sd` reflecting
sample size. New sources start with a low prior weight. The tempering factor `τ` is fitted by the
Auditor on rolling windows to minimise log score and ECE.

## 11. Skeptic check catalogue

| Check | Type | Trigger | Effect |
|---------------------|------------|------------------------------------------------------|---------------------|
| Stale data | code | Last input older than the tier threshold | widen or block |
| Single-source | code | Event evidence with corroboration = 1 | downweight |
| Quote mismatch | code | Quoted span absent from the raw document | reject evidence |
| Contradiction | code + LLM | Opposing claims about the same fact | downweight both, flag |
| Look-ahead risk | code | `valid_time` after `known_time`, or published after `as_of` | reject |
| Sensitivity | code | Removing any single item flips the top scenario | widen, block proposals |
| Concentration | code | One cluster exceeds X% of total effective weight | downweight the cluster |
| Regime mismatch | code | Evidence type historically unreliable in this regime | downweight |
| Narrative critique | LLM | Deep analysis only: missing counter-evidence, overreach | flag only |
| Proposal sanity | code | Proposal inconsistent with the belief or no-edge | block |

## 12. Risk Warden rules

All limits are **per tenant** unless marked platform-wide, and all are stored in the tenant's
trading settings rather than in environment variables.

| Rule | Parameter |
|-----------------------------------|-------------------------------------------|
| Max position value per symbol | `risk.max_position_value` |
| Max portfolio gross exposure | `risk.max_gross_exposure` |
| Max sector exposure | `risk.max_sector_pct` |
| Max daily realised plus unrealised loss | `risk.max_daily_loss`, breach triggers the tenant kill switch |
| Max orders per minute | `risk.max_orders_per_min` per tenant, plus a platform-wide cap **[VERIFY]** V8, V18 |
| F&O ban list | Block banned symbols |
| Circuit proximity | Block within X% of a circuit limit |
| Liquidity | Quantity ≤ Y% of recent average volume |
| Market status | Only inside allowed session windows |
| Price band | Limit price within Z% of LTP |
| Duplicate detection | Same symbol, side and quantity within a window |
| Belief consistency | Proposal must match a non-no-edge, actionable belief |
| Tenant trading enabled | Trading must be explicitly enabled for the tenant |
| Platform kill switch off | Platform-wide |

Every rule is evaluated, every result is recorded in `risk_results[]`, and any failure rejects the
proposal.

## 13. OMS state machine

| From | Event | To |
|---------------------------------|--------------------------------|---------------------|
| — | proposal created | `proposed` |
| `proposed` | all risk checks pass | `risk_checked` |
| `proposed` | any risk fail or Skeptic block | `rejected` |
| `risk_checked` | approval requested | `awaiting_approval` |
| `awaiting_approval` | tenant approves | `approved` |
| `awaiting_approval` | tenant rejects | `rejected` |
| `awaiting_approval` | timeout | `expired` |
| `approved` | kill switch on, tenant or platform | `cancelled` |
| `approved` | broker accepts | `submitted` |
| `submitted` | partial fill | `partially_filled` |
| `submitted` or `partially_filled` | full fill | `filled` |
| `submitted` | broker rejects | `broker_rejected` |
| `submitted` | cancel confirmed | `cancelled` |
| `filled` | reconciliation match | `reconciled` |

Broker interface: `place_order`, `modify_order`, `cancel_order`, `get_order`, `get_orders`,
`get_positions`, `get_holdings`. Every call takes a tenant-scoped session. `SimBroker` fills
against replay or live quotes with configurable slippage and latency models.

## 14. Tenancy requirements

Normative requirements; the design rationale is in [`MULTI-TENANCY.md`](archive/MULTI-TENANCY.md).

| ID | Requirement |
|------|---------------------------------------------------------------------------------------------------|
| TEN-1 | Every table in `tenant`, `app` and `trading` has `tenant_id uuid NOT NULL`, RLS enabled and forced, and a policy with `USING` and `WITH CHECK` |
| TEN-2 | The application database role is not a table owner and does not have `BYPASSRLS` |
| TEN-3 | `app.tenant_id` is set with `SET LOCAL` inside a transaction for every tenant-scoped operation |
| TEN-4 | `current_setting('app.tenant_id')` is read without `missing_ok`, so an unset context raises |
| TEN-5 | `TenantContext` is a required, explicit argument on every class T repository method; no default, no `Optional` |
| TEN-6 | Tenant identity derives only from a verified token or an authorised tenant-switch exchange |
| TEN-7 | Cross-tenant object access returns `404` |
| TEN-8 | Every class T Redis key matches `t:{tenant_id}:*`, built through the helper in `packages/tenancy` |
| TEN-9 | Every class T event carries `tenant_id`; consumers reject it when absent |
| TEN-10 | Broker credentials use per-tenant envelope encryption; no read path exists |
| TEN-11 | An LLM request carrying data from more than one tenant is refused by the gateway |
| TEN-12 | A tenant-input LLM task never reuses a cache entry created for another tenant |
| TEN-13 | Quotas are enforced per tenant at the points listed in [`MULTI-TENANCY.md`](archive/MULTI-TENANCY.md) §8.1 |
| TEN-14 | Work classes have separate task queues with per-tenant admission control |
| TEN-15 | Tenant creation is atomic; deletion is verified by a job that asserts zero residual rows |
| TEN-16 | Export enumerates class T tables from a registry shared with the deletion job and the isolation tests |
| TEN-17 | `tenant_id` never appears as a Prometheus metric label |
| TEN-18 | The isolation suite in §16 runs on every commit and blocks the release on failure |
| TEN-19 | Support access to tenant content requires a consented, time-boxed, read-only session |
| TEN-20 | No cross-tenant aggregate is exposed without an ADR documenting its k-anonymity |

## 15. Replay harness

- **Datasets**: manifests pointing at recorded topic dumps and object-store raw payloads for a
  period.
- **Modes**: `deterministic` (one consumer thread per partition, fixed ordering, LLM responses
  served from the recorded cache) and `realistic` (parallel, LLM live or cached).
- **Isolation**: the ledger is written to an isolated schema or database. Replay runs with a
  synthetic tenant and cannot connect with a role that can write production tenant data.
- **Outputs**: a comparison tool diffs outputs across runs; a calibration report is produced.
- **LLM cache**: every call is recorded by (prompt version, input hash, model) so deterministic
  replays never contact a provider.

## 16. Testing strategy

| Level | What | Tools |
|-------------|---------------------------------------------------------------------------------------|---------------------|
| Unit | Domain logic, math, validators | pytest |
| Property | Belief invariants (probabilities sum to 1, monotonic decay, challenges never raise confidence), bar builder invariants | Hypothesis |
| Contract | Event schema compatibility, API schema | Schema diff in CI |
| **Isolation** | The full suite in [`MULTI-TENANCY.md`](archive/MULTI-TENANCY.md) §14 | pytest, testcontainers |
| Integration | Services against real Redpanda, Postgres and Redis | testcontainers, Compose |
| Replay | A recorded week yields identical outputs; calibration regression | Replay harness |
| Fault | Kill services mid-workflow, broker disconnects, Redis flush, tenant context loss | Scripted chaos |
| Load | WebSocket fan-out, tick throughput per tier, **many tenants** for fairness | locust or k6 |
| LLM evals | Extraction accuracy on a labelled set, quote validity, refusal to produce numbers, prompt-injection resistance | Custom eval suite |
| Security | Authentication and authorisation matrix per role, token replay, IDOR probes | pytest plus a checklist |

## 17. Observability requirements

Minimum metrics: `tick_to_screen_seconds` (histogram), `event_to_belief_seconds`,
`consumer_lag{group,topic}`, `ws_connections`, `ws_conflated_drops_total`, `belief_updates_total`,
`no_edge_ratio`, `llm_tokens_total{task}`, `llm_cost_total`, `llm_latency_seconds`,
`evidence_rejected_total{reason}`, `challenges_total{check}`, `orders_total{state}`,
`risk_rejections_total{rule}`, `coverage_80{horizon,regime}`, `quota_rejections_total{dimension}`,
`active_tenants`, `tenant_context_missing_total` (must stay at zero).

Dashboards: market-hours health, real-time latency, agents and LLM, calibration, trading, tenants
and quotas, platform cost.

Alerts: feed down, consumer lag above threshold, coverage breach, LLM budget at 80% and 100%,
reconciliation mismatch, kill switch toggled, `tenant_context_missing_total` above zero, isolation
test failure, authentication failure spike, quota rejection spike for a single tenant.

## 18. ADR template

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

ADRs 0001–0022 exist; 0013–0022 are drafted as `proposed` pending the owner's acceptance. Additional ADRs required by this version:

| ADR | Subject | Needed by |
|------|-----------------------------------------------------|-----------|
| 0013 | Tenancy model: shared schema with RLS | Phase 01 |
| 0014 | Authentication and session design | Phase 01 |
| 0015 | Per-tenant secret encryption and key management | Phase 01 |
| 0016 | Quota model and enforcement points | Phase 01 |
| 0017 | Frontend stack for the minimal UI | Phase 02 |
| 0018 | Quantile model library choice | Phase 03 |
| 0019 | Deep-analysis cache sharing across tenants | Phase 06 |
| 0020 | Production deployment target | Phase 08 |
| 0021 | Skip Dagster; use Temporal and scripts for pipelines | Phase 03 |
| 0022 | Live order path: Angel One first, Kite optional | Phase 08 |

## 19. Verification register

| ID | Item | Verify against | Needed by | Status |
|-----|-----------------------------------------------------------|-----------------------------|-----------|--------|
| V1 | Kite Connect pricing and inclusions | Zerodha docs | Phase 00 | **Done** — ₹500/month per API key, includes REST, historical and WebSocket. `research/broker.md` |
| V2 | KiteTicker instrument and connection limits | Kite docs | Phase 02 | **Done** — 3,000 instruments per connection, 3 connections per key. `research/broker.md` |
| V3 | Access token validity and re-login | Kite docs | Phase 02 | **Done** — expires daily about 06:45–07:30 IST, manual re-login, no refresh token. `research/broker.md` |
| V4 | Retail tick feed granularity | Kite docs | Phase 02 | **Done** — per-request lookback caps, 60 days for 1-minute up to 2000 days for daily. `research/broker.md` |
| V5 | NSE and BSE data terms for automated access | Exchange sites | Phase 00 | **Done, grey area** — automated scraping without consent is prohibited; treated as personal, non-critical, non-redistributed. **Re-opened by V17 for multi-tenant use.** `research/exchange-data.md` |
| V6 | nselib and jugaad-data functionality and maintenance | Project repositories | Phase 04 | **Done, tested live** — bulk and block deals, ban list and constituents work; `cash_market` broken on import; `xlrd` must be pinned. `research/nse-libraries.md` |
| V7 | News source licensing | Provider terms | Phase 05 | **Done for personal use** — BSE announcements RSS and Economic Times markets RSS chosen. **Re-opened by V17.** `research/news-sources.md` |
| V8 | SEBI retail algo framework: algo IDs, static IP, order-rate thresholds | SEBI circulars, broker notices | Phases 07–08 | **Initial pass** — static IP whitelisting and a 10 orders/second threshold noted; re-verify against primary circular text. `research/regulation.md` |
| V9 | Temporal Python SDK features | Temporal docs | Phase 06 | Not researched |
| V10 | TimescaleDB and Redpanda licences | Vendor licences | Phase 00 | **Done** — both free to self-host, restricted from resale as a hosted service. **Re-check before offering StockSense infrastructure as a service.** `research/tooling.md` |
| V11 | pgvector index types | pgvector docs | Phase 05 | Not researched |
| V12 | `arch`, `hmmlearn`, scoring library APIs | Library docs | Phase 03 | Versions checked; `hmmlearn` and `properscoring` flagged low-velocity; full API verification outstanding |
| V13 | Adaptive conformal inference method | Original papers | Phase 03 | Not researched |
| V14 | NSE session timings and holiday calendar source | NSE | Phase 02 | **Done** — timings recorded; holiday calendar transcribed yearly into `packages/config`, not scraped |
| **V15** | **Whether serving beliefs, forecasts, screeners or proposals to third parties in India requires SEBI registration, and what obligations follow** | **Qualified Indian securities lawyer** | **Before any non-personal use; gates Phase 08 launch** | **Not started — blocking** |
| **V16** | **Data-protection obligations for Indian users: consent, retention, breach notification, grievance officer** | **Privacy counsel** | Before public launch | **Not started — blocking** |
| **V17** | **Whether each data source's terms permit use in a product served to third parties** | Source terms, in writing | Before public launch | **Not started — blocking** |
| **V18** | **Whether the broker's API terms permit a third-party app to connect many users' accounts, and what registration that needs** | Broker API terms and support | Before Phase 08 | **Not started — blocking** |
| V19 | Production Postgres, Redis and object-store choices, with backup, PITR and restore-drill evidence | Vendor docs, own drill | Phase 08 | Not started |
| V20 | LLM provider terms on data retention and training on submitted content, for third-party user data | Provider terms | Phase 05 | Not started |
