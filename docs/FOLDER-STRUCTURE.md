# StockSense — Target Folder Structure

| Field | Value |
|--------------|-------------------------------------------------------------------------|
| Document     | Folder structure, shipped-product target |
| Status       | Specification — documents the target, does not create it |
| Last updated | 2026-11-04 |
| Related      | [`ARCHITECTURE.md`](ARCHITECTURE.md) §4, [`TRD.md`](TRD.md) §5, [`UI-SPEC.md`](UI-SPEC.md) |

This is the shape the repository takes when the product is complete and serving many tenants.
Directories are created by the phase that needs them, never in advance. The **Phase** column says
which phase creates each one, and the **State** column says what exists as of 2026-11-16.

State key: `built` exists and is exercised · `partial` exists, incomplete · `empty` directory
exists with no content · `planned` does not exist yet.

---

> **Layout update (2026-11-04):** the Python workspace now lives under `backend/` and the web
> app is `frontend/`. Read every `packages/`, `services/`, `workflows/`, `pipelines/`, `replay/`,
> `tests/` and `infra/{scripts,migrations,topics.yaml,universes}` path below as relative to
> `backend/` (scripts and migrations are `backend/scripts` and `backend/migrations`), `web/` as
> `frontend/` plus `tools/dev-dashboard/`. See ADR-0001.

## Contents

1. [Top level](#1-top-level)
2. [packages/ — shared libraries](#2-packages--shared-libraries)
3. [services/ — runtime services](#3-services--runtime-services)
4. [workflows/ — durable workflows](#4-workflows--durable-workflows)
5. [pipelines/ — batch and training](#5-pipelines--batch-and-training)
6. [replay/ — determinism harness](#6-replay--determinism-harness)
7. [web/ — the frontend](#7-web--the-frontend)
8. [prompts/ and evals/](#8-prompts-and-evals)
9. [infra/ — infrastructure and deployment](#9-infra--infrastructure-and-deployment)
10. [tests/ — cross-service suites](#10-tests--cross-service-suites)
11. [docs/ and ops/](#11-docs-and-ops)
12. [Rules for placing new code](#12-rules-for-placing-new-code)
13. [Service anatomy](#13-service-anatomy)
14. [Package anatomy](#14-package-anatomy)
15. [Naming conventions](#15-naming-conventions)

---

## 1. Top level

```
stocksense/
├── README.md                     # what the project is, status, stack, how to run
├── CONTRIBUTING.md               # engineering rules, the per-phase loop, PR checklist
├── LICENSE
├── SECURITY.md                   # how to report a vulnerability, our response SLA
├── CHANGELOG.md                  # user-visible changes per release
├── Makefile                      # the only entry point developers need to memorise
├── pyproject.toml                # uv workspace root, ruff and mypy config
├── uv.lock                       # pinned dependency graph, the version source of truth
├── .env.example                  # every setting, documented, no secrets
├── .pre-commit-config.yaml
├── .gitignore
├── .dockerignore
├── .github/
│   ├── workflows/
│   │   ├── ci.yml                # lint, typecheck, test, schema compatibility
│   │   ├── isolation.yml         # the tenant isolation suite, blocking
│   │   ├── migrations.yml        # migration lint: class comment, RLS, index convention
│   │   ├── evals.yml             # LLM evals on prompt or model change
│   │   └── release.yml           # build and publish images, tag, changelog
│   ├── ISSUE_TEMPLATE/
│   └── pull_request_template.md
├── docs/                         # the documentation set, see §11
├── packages/                     # shared Python libraries, see §2
├── services/                     # runtime services, see §3
├── workflows/                    # Temporal workflows, see §4
├── pipelines/                    # Dagster jobs, see §5
├── replay/                       # replay harness, see §6
├── web/                          # frontend, see §7
├── prompts/                      # versioned LLM prompts, see §8
├── evals/                        # LLM evaluation suite, see §8
├── infra/                        # compose, k8s, migrations, dashboards, see §9
├── ops/                          # runbooks, go-live plans, incident records, see §11
├── scripts/                      # developer and operator scripts
└── tests/                        # cross-service suites, see §10
```

| Path | Phase | State |
|---|:-:|---|
| `README.md`, `CONTRIBUTING.md`, `Makefile`, `pyproject.toml`, `uv.lock`, `.env.example`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml` | 00 | built |
| `SECURITY.md`, `CHANGELOG.md` | 08 | built |
| `LICENSE` | 08 | planned (owner decision) |
| `.github/workflows/isolation.yml`, `migrations.yml` | 01 | planned |
| `.github/workflows/evals.yml` | 05 | planned |
| `.github/workflows/release.yml` | 08 | planned |
| `scripts/` | 01 | planned (scripts currently live in `backend/scripts/`) |
| `ops/` | 08 | planned |

## 2. `packages/` — shared libraries

Every package is an installable uv workspace member named `stocksense_<name>`, with `src/` layout
and a `py.typed` marker.

```
packages/
├── schemas/            # Pydantic event and API schemas; the schema export used by CI
├── domain/             # core types: Instrument, Bar, Evidence, Belief, Forecast, Order, Tenant
├── clock/              # Clock abstraction: LiveClock, ReplayClock
├── events/             # producer and consumer wrappers, idempotency, tracing, envelope
├── data_access/        # repositories for Postgres, Timescale, Redis, object store
├── config/             # typed settings, trading calendar, holiday list
├── observability/      # logging, metrics, tracing setup
├── market_data/        # provider-neutral market data: angelone/, kite/, base interfaces
├── quant/              # volatility, regime, conformal, metrics, baselines, walk-forward
├── tenancy/            # TenantContext, key builders, RLS session helpers, table registry
├── security/           # envelope encryption, token issuance and verification, password hashing
├── quotas/             # quota definitions, counters, enforcement decorators
├── llm_client/         # client for the LLM gateway
└── tools/              # read-only agent tool functions
```

| Package | Purpose and the rule it enforces | Phase | State |
|---|---|:-:|---|
| `schemas` | Every event and API model. Nothing crosses a service boundary without a schema here | 01 | built |
| `domain` | Pure types and invariants, no I/O. Property tests live beside it | 01 | built |
| `clock` | The only source of time. A lint test forbids `datetime.now()` elsewhere | 01 | built |
| `events` | Envelope construction, idempotency keys, trace propagation, DLQ handling | 01 | built |
| `data_access` | Repositories. Class T methods require `TenantContext` as the first argument | 01 | partial |
| `config` | Typed settings and the hand-transcribed NSE holiday calendar | 01 | built |
| `observability` | Structured logs with allow-listed fields, metrics, OTel setup | 01 | built |
| `market_data` | Broker abstraction, so a provider change is one adapter | 02 | partial |
| `quant` | All deterministic modelling. No service-specific code | 03 | built |
| `tenancy` | `TenantContext`, `tenant_key()`, `with_tenant()` transaction helper, the class T table registry shared by export, deletion and tests | 01 | planned |
| `security` | Envelope encryption, JWT issue and verify, Argon2 password hashing. The only place crypto lives | 01 | planned |
| `quotas` | Quota dimensions, Redis counters, the `@enforces_quota` decorator | 01 | planned |
| `llm_client` | In-process LLM gateway: budget hard stop, caching, redaction, recording and replay; no provider SDK appears anywhere else | 05 | partial (library, not a service; no live model call yet) |
| `tools` | The deterministic functions agents may call. Read-only by construction | 05 | planned |

## 3. `services/` — runtime services

```
services/
├── gateway/            # REST, SSE, auth, tenant resolution, quotas
├── push/               # WebSocket fan-out, conflation
├── tenant/             # tenants, users, members, broker connections, export, deletion
├── usage/              # metering, quota state, rollups, cost attribution
├── conversation/       # chat sessions, context, citations
├── conductor/          # intent routing, snapshot pinning, admission control
├── llm_gateway/        # single LLM egress
├── tick_ingest/        # broker feed to market.ticks
├── stream_engine/      # bars, features, signals, online regime
├── ranking/            # screener lists
├── sentinel/           # alert rule evaluation
├── scouts/
│   ├── price/          # historical bars, corporate actions
│   ├── news/
│   ├── filings/
│   ├── flow/           # FII/DII, OI, deals, ban list
│   └── portfolio/      # per-tenant holdings sync
├── analysts/
│   ├── technical/
│   ├── fundamental/
│   ├── event/
│   └── regime/
├── skeptic/            # challenge checks
├── narrator/           # summaries and answers
├── quant_core/         # model serving and batch model jobs
├── belief_engine/      # evidence to beliefs
├── auditor/            # forecast resolution, reliability, tempering, drift
├── oms/                # policy, risk warden, orders, brokers, reconciliation
└── sample/             # reference service showing the conventions
```

| Service | Class | Phase | State |
|---|:-:|:-:|---|
| `sample` | — | 01 | built |
| `tick_ingest` | S | 02 | partial — live feed unverified |
| `stream_engine` | S | 02 | built |
| `push` | S + T | 02 | built |
| `gateway` | S + T | 02 | partial |
| `scouts/price` | S | 02 | built |
| `tenant` | T + P | 01 | planned |
| `usage` | T + P | 01 | planned |
| `quant_core` | S | 03 | planned |
| `belief_engine` | S | 04 | partial (maths in `packages/belief`, run by `auditor/beliefs.py`; no service) |
| `auditor` | S | 03, extended 04 | partial (EOD batch library and job, not an event consumer) |
| `ranking` | S | 04 | planned |
| `analysts/technical` | S | 04 | planned |
| `scouts/flow` | S | 04 | planned |
| `llm_gateway` | S + T | 05 | planned |
| `scouts/news` | S | 05 | partial (RSS adapter built, no feed configured) |
| `scouts/filings` | S | 05 | planned |
| `analysts/event`, `analysts/fundamental`, `analysts/regime` | S | 05 | planned |
| `skeptic` | S | 05 | partial (code checks and LLM critique in `packages/agents`, no service) |
| `narrator` | S | 05 | partial (in `packages/agents`, no service) |
| `conductor`, `conversation` | T | 05 | partial (`packages/agents` conductor rules; chat router in the gateway) |
| `sentinel` | T | 06 | partial (runs inside `auditor/sentinel_job.py`, not a service) |
| `scouts/portfolio` | T | 06 | planned |
| `oms` | T | 07, live in 08 | partial (library `packages/trading` plus Temporal activities) |

## 4. `workflows/` — durable workflows

```
workflows/
├── worker_main.py          # worker entry point, one process per task queue
├── task_queues.py          # queue names and routing
├── admission.py            # per-tenant fairness for queued work
├── deep_analysis/          # workflow.py, activities.py
├── chat_turn/
├── trade_proposal/
├── eod/                    # workflow.py, activities.py, schedule.py
├── replay/
└── common/                 # progress.py, snapshot.py, budgets.py, retry_policies.py, tenancy.py
```

Phase 06 creates this, except `trade_proposal/` (Phase 07). State: `partial` (a single worker with DeepAnalysis, Eod and TradeProposal workflows; no per-queue workers).

## 5. `pipelines/` — batch and training

```
pipelines/
├── definitions.py          # Dagster definitions entry point
├── assets/                 # features, labels, models, calibration
├── jobs/
│   ├── backfill_features.py
│   ├── fit_priors.py
│   ├── build_lr_tables.py
│   ├── train_quantile_models.py
│   ├── walk_forward_report.py
│   ├── evaluate_candidate.py
│   ├── usage_rollup.py             # per-tenant cost attribution
│   └── retention_sweep.py          # per-tenant data retention
├── schedules/
└── resources/                      # database, object store, MLflow resources
```

Phases 03 (models) and 06 (operational jobs). State: `empty`.

## 6. `replay/` — determinism harness

```
replay/
├── src/stocksense_replay/
│   ├── recorder.py            # record a live session to a dataset
│   ├── session_recorder.py    # scheduled daily recording
│   ├── player.py              # feed a dataset through the system
│   ├── comparator.py          # diff two runs
│   └── isolation.py           # isolated schema or database per run
├── manifests/                 # dataset descriptors
└── tests/
```

Phase 01. State: `built`.

## 7. `web/` — the frontend

The current `tools/dev-dashboard/` is a vanilla-JS development page. The product frontend is a
separate application; the stack is **[DECISION]** ADR-0017 and the design is specified in
[`UI-SPEC.md`](UI-SPEC.md).

```
web/
├── dev-dashboard/              # kept: a dependency-free page for debugging the feed
└── app/                        # the product frontend
    ├── package.json
    ├── tsconfig.json
    ├── index.html
    ├── public/
    └── src/
        ├── main.tsx
        ├── router.tsx
        ├── api/
        │   ├── client.ts          # fetch wrapper: auth, tenant header, problem+json, retries
        │   ├── endpoints.ts       # one typed function per REST endpoint
        │   ├── types.ts           # generated from the OpenAPI schema, never hand-written
        │   ├── socket.ts          # WebSocket: subscribe, resume, conflation-aware
        │   └── sse.ts             # chat and progress streams
        ├── auth/
        │   ├── session.ts         # token storage, refresh, logout
        │   └── guards.tsx         # route guards by role
        ├── tenant/
        │   ├── context.tsx        # active workspace, switcher
        │   └── quota.tsx          # quota state and the banner it drives
        ├── pages/
        │   ├── Login.tsx
        │   ├── Register.tsx
        │   ├── Onboarding.tsx
        │   ├── Dashboard.tsx
        │   ├── Stock.tsx
        │   ├── Chat.tsx
        │   ├── Alerts.tsx
        │   ├── Calibration.tsx
        │   ├── Proposals.tsx
        │   ├── Orders.tsx
        │   └── settings/
        │       ├── Workspace.tsx
        │       ├── Members.tsx
        │       ├── Broker.tsx
        │       ├── Trading.tsx
        │       ├── Usage.tsx
        │       └── Data.tsx        # export and delete
        ├── components/
        │   ├── primitives/         # Button, Input, Select, Dialog, Table, Tabs, Toast
        │   ├── data/               # ScenarioBar, RangeBar, RegimeChip, Sparkline, Quantiles
        │   ├── state/              # Loading, Empty, ErrorState, StaleBadge, NoEdgeBadge, QuotaBanner
        │   └── layout/             # AppShell, SideNav, TopBar, PageHeader
        ├── styles/
        │   ├── tokens.css          # the entire design system: colours, type, spacing
        │   └── base.css
        ├── lib/                    # formatting: money, percent, time in IST, relative age
        └── test/                   # component and route tests
```

Phase 02 creates `app/` as a shell; each later phase adds its pages. State: `dev-dashboard` built,
`app/` planned.

## 8. `prompts/` and `evals/`

```
prompts/
├── classify/intent@v1.md
├── extract/event_evidence@v1.md
├── interpret/fundamental@v1.md
├── critique/deep_analysis@v1.md
└── narrate/chat_answer@v1.md

evals/
├── datasets/
│   ├── event_extraction_v1.jsonl
│   ├── chat_prompts_v1.jsonl
│   └── injection_attacks_v1.jsonl
├── run_evals.py
└── reports/
```

Prompts are files, versioned in the filename, and the version is recorded on every LLM output so an
answer can be traced to the exact prompt that produced it. Phase 05. State: `planned`.

## 9. `infra/` — infrastructure and deployment

```
infra/
├── compose/
│   ├── docker-compose.infra.yml        # Redpanda, Postgres, Redis, MinIO, Temporal, observability
│   ├── docker-compose.services.yml     # the application services
│   ├── docker-compose.workflows.yml    # Temporal workers
│   ├── docker-compose.live.yml         # live-trading profile with guards
│   └── docker-compose.observability.yml
├── migrations/                         # 0001.sql onward; each states its table class
├── topics.yaml                         # topic definitions, partitions, retention
├── universes/                          # nifty50.txt and others
├── grafana/
│   ├── dashboards/                     # platform, realtime-latency, agents-llm, calibration,
│   │                                   # trading, tenants-quotas, platform-cost
│   └── provisioning/
├── prometheus/
├── otel/
├── k8s/                                # production manifests or Helm chart [DECISION] ADR-0020
│   ├── base/
│   └── overlays/{staging,production}/
└── scripts/
    ├── run_migrations
    ├── create_topics
    ├── run_services
    ├── seed_universe
    ├── record_session
    ├── wait_for_infra
    ├── reset_dev
    ├── seed_demo_tenant                # a tenant with sample data, for development
    ├── verify_isolation                # runs the isolation suite against a live database
    ├── export_tenant
    ├── delete_tenant
    └── preflight_live                  # the Phase 08 pre-session checklist
```

| Path | Phase | State |
|---|:-:|---|
| `compose/docker-compose.infra.yml`, `migrations/`, `topics.yaml`, `universes/`, `grafana/`, `prometheus/`, `otel/`, most of `scripts/` | 01–02 | built |
| `compose/docker-compose.services.yml` | 02 | planned |
| `scripts/seed_demo_tenant`, `verify_isolation`, `export_tenant`, `delete_tenant` | 01 | planned |
| `compose/docker-compose.workflows.yml` | 06 | planned |
| `compose/docker-compose.live.yml`, `scripts/preflight_live`, `k8s/` | 08 | planned |

## 10. `tests/` — cross-service suites

Unit tests live next to the code they test, inside each package and service. This directory holds
only suites that span services.

```
tests/
├── unit/              # repository-wide lint-style tests: no direct clock calls, no raw tenant keys
├── isolation/         # the full tenant isolation suite — blocking in CI
│   ├── test_table_registry.py
│   ├── test_rls_policies.py
│   ├── test_index_convention.py
│   ├── test_two_tenant_crud.py
│   ├── test_context_unset.py
│   ├── test_cross_tenant_probe.py
│   ├── test_cache_keys.py
│   ├── test_event_envelope.py
│   ├── test_prompt_isolation.py
│   ├── test_deletion_complete.py
│   └── test_export_complete.py
├── integration/       # services against real infrastructure
├── replay/            # determinism and calibration regression
├── property/          # invariants spanning services
├── fault/             # chaos: kill services, drop connections, flush Redis
├── load/              # tick throughput, WebSocket fan-out, many-tenant fairness
└── security/          # auth matrix, token replay, IDOR probes
```

Phase 01 creates `isolation/` and `security/`. State: `unit/` and `replay/` have content, the rest
are empty.

## 11. `docs/` and `ops/`

```
docs/
├── README.md                 # the index and the glossary
├── PRD.md
├── ARCHITECTURE.md
├── TRD.md
├── MULTI-TENANCY.md
├── FOLDER-STRUCTURE.md       # this file
├── UI-SPEC.md
├── API.md                    # generated from OpenAPI, committed for review
├── conventions.md
├── trading-policy.md         # Phase 07
├── compliance.md             # Phase 08
├── PHASE-00-research-and-bootstrap.md
├── PHASE-01-foundation.md
├── PHASE-02-realtime-data.md
├── PHASE-03-uncertainty-core.md
├── PHASE-04-belief-layer.md
├── PHASE-05-agents-and-chat.md
├── PHASE-06-alerts-and-deep-analysis.md
├── PHASE-07-risk-oms-paper-trading.md
├── PHASE-08-live-trading-and-launch.md
├── adr/                      # 0001 onward
├── runbooks/                 # decided 2026-11-16: runbooks live here, not under ops/
│   ├── token-refresh.md, feed-down.md, reconciliation-mismatch.md, stuck-order.md
│   ├── kill-switch.md, broker-outage.md, end-of-day-failure.md, llm-outage.md
│   └── database-recovery.md, tenant-data-request.md, suspected-data-leak.md, incident-template.md
└── research/                 # verified findings per source

ops/
├── go-live-plan.md
├── rollback-plan.md
├── oncall.md
└── incidents/                       # one file per incident, post-mortems
```

## 12. Rules for placing new code

| If it is… | It goes in… | Because |
|---|---|---|
| A type with invariants and no I/O | `packages/domain` | Property-testable, importable everywhere |
| A Pydantic model crossing a boundary | `packages/schemas` | CI checks compatibility |
| A database, Redis or object-store query | `packages/data_access` | One place enforces tenancy |
| Anything touching time | via `packages/clock` | Replay determinism |
| Anything touching tenancy | `packages/tenancy` | Single enforcement point |
| Anything touching crypto or tokens | `packages/security` | Auditable surface |
| Deterministic maths | `packages/quant` | Reusable by services, pipelines and replay |
| A long-running process with endpoints | `services/<name>` | Deployable unit |
| Multi-step work that must survive a restart | `workflows/` | Temporal durability |
| Scheduled batch or training work | `pipelines/` | Dagster |
| A provider SDK call | the matching adapter package | Swappable, mockable |
| An LLM prompt | `prompts/<task>/<name>@vN.md` | Versioned and traceable |
| A migration | `backend/migrations/NNNN_*.sql` | Ordered, with a class comment |
| A test for one module | beside that module | Fast feedback |
| A test spanning services | `tests/<level>/` | Needs infrastructure |

Two rules that are mechanically enforced and worth stating alone: **no service imports another
service** (they communicate only through events and HTTP), and **no provider SDK is imported
outside its adapter package**.

## 13. Service anatomy

Every service looks the same, which is why `services/sample` exists.

```
services/<name>/
├── pyproject.toml
├── Dockerfile
├── README.md                       # what it does, what it consumes, what it emits
├── src/stocksense_<name>/
│   ├── __init__.py
│   ├── main.py                     # ASGI app or consumer entry point, wiring only
│   ├── settings.py                 # service-specific settings extending packages/config
│   ├── handlers.py                 # event handlers, thin
│   ├── <domain modules>.py         # the actual logic, pure where possible
│   ├── repositories.py             # thin wrappers over packages/data_access
│   └── py.typed
└── tests/
    ├── test_<module>.py
    └── conftest.py
```

Conventions: `main.py` contains no business logic; health, readiness and metrics endpoints come
from `packages/observability`; every consumer is idempotent; logic that could live in a package
does.

## 14. Package anatomy

```
packages/<name>/
├── pyproject.toml
├── README.md
├── src/stocksense_<name>/
│   ├── __init__.py                 # the public API, explicit __all__
│   ├── <modules>.py
│   └── py.typed
└── tests/
```

Packages must not import services, must not read environment variables directly (settings are
passed in), and must not perform I/O unless that is their purpose.

## 15. Naming conventions

| Thing | Convention | Example |
|---|---|---|
| Service directory | `snake_case` | `belief_engine` |
| Service name in logs and metrics | `kebab-case` | `belief-engine` |
| Python package | `stocksense_<name>` | `stocksense_quant` |
| Kafka topic | `<domain>.<event>` | `evidence.created` |
| Postgres schema | lower, by class | `ledger`, `app`, `trading`, `platform` |
| Postgres table | `snake_case`, plural | `belief_versions` |
| Migration file | `NNNN_description.sql` | `0013_tenancy_and_rls.sql` |
| Redis shared key | `<kind>:<id>` | `belief:INFY:5d` |
| Redis tenant key | `t:{tenant_id}:<kind>` | `t:9f...:alerts` |
| Object store shared prefix | `shared/<kind>/...` | `shared/raw/news/2026-10-06/` |
| Object store tenant prefix | `tenants/{tenant_id}/<kind>/` | `tenants/9f.../exports/` |
| Prompt file | `<task>/<name>@vN.md` | `extract/event_evidence@v2.md` |
| Grafana dashboard | `kebab-case.json` | `tenants-quotas.json` |
| Frontend component | `PascalCase.tsx` | `ScenarioBar.tsx` |
| Frontend route | lower, plural | `/stocks/:symbol` |

All timestamps are stored in UTC and displayed in IST. All generated IDs are UUIDv7.
