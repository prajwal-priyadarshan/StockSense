<div align="center">

# StockSense

### A real-time, multi-agent finance analyst for Indian equities

*It tells you what it thinks, how sure it is, why, and how reliable it has been before.*

[![CI](https://github.com/prajwal-priyadarshan/StockSense-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/prajwal-priyadarshan/StockSense-AI/actions/workflows/ci.yml)
![Phase](https://img.shields.io/badge/Current%20phase-Live%20feed%20and%20multi--tenancy-f59e0b?style=flat-square)
![Stage](https://img.shields.io/badge/Stage-Pre--alpha-lightgrey?style=flat-square)
![Market](https://img.shields.io/badge/Market-NSE%20%2F%20BSE-0ea5e9?style=flat-square)
![Not investment advice](https://img.shields.io/badge/Not-Investment%20Advice-ef4444?style=flat-square)

<br/>

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Redpanda](https://img.shields.io/badge/Redpanda-EB1924?style=for-the-badge&logo=redpanda&logoColor=white)
![TimescaleDB](https://img.shields.io/badge/TimescaleDB-FDB515?style=for-the-badge&logo=timescale&logoColor=black)
![Redis](https://img.shields.io/badge/Redis-DC382D?style=for-the-badge&logo=redis&logoColor=white)
![Temporal](https://img.shields.io/badge/Temporal-000000?style=for-the-badge&logo=temporal&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)

</div>

> **Direction (December 2026).** StockSense is being finished as a **multi-agent stock analysis platform**:
> specialist agents analyse each stock, a Skeptic challenges them, and the system combines their evidence into a
> calibrated, cited view. It places no orders; the trading path has been removed
> ([ADR 0023](docs/adr/0023-multi-agent-platform-scope.md)). The plan, the file map and the build phases are in
> [`docs/MULTI-AGENT-PLATFORM-PLAN.md`](docs/MULTI-AGENT-PLATFORM-PLAN.md). Sections below that describe trading or
> multi-tenancy are history and will be rewritten in phase 6 of the plan.

---

## Contents

[Overview](#overview) · [System at a glance](#system-at-a-glance) · [How a belief is made](#how-a-belief-is-made) · [Technology stack](#technology-stack) · [Stack by phase](#stack-by-phase) · [Roadmap](#roadmap) · [Project status](#project-status) · [Repository layout](#repository-layout) · [Getting started](#getting-started) · [Documentation](#documentation)

---

## Overview

Open the app during market hours and you see your stocks live: prices, a screener, and for each
stock a **belief state** made of scenario probabilities (Re-rating, Range-bound, De-rating), a
forecast range per horizon, the current market regime, and the evidence behind all of it. You can
chat with it, receive alerts when a belief shifts, and approve paper or live trades it proposes.

| What makes it different | How |
|---|---|
| **Calibrated, not confident** | Stated probabilities and intervals are scored against outcomes, and the system learns how much to trust itself |
| **Code computes, LLMs interpret** | Every number comes from deterministic code; LLM agents only extract evidence and explain |
| **Traceable** | Every number and claim links to evidence and raw data |
| **Honest** | When evidence conflicts or uncertainty is too wide, it says **"no edge"** |
| **Adversarial by design** | A Skeptic agent attacks every conclusion before it is shown or acted on |
| **Built for India** | NSE/BSE realities: F&O ban lists, circuit limits, FII/DII flows, bulk and block deals |
| **Replayable** | Any recorded period replays to byte-identical outputs |
| **Safe action** | Trades need your approval, hard risk limits live in code, and a kill switch halts everything |

It is **not** a way to beat the market, a high-frequency system, or a multi-user product. Success is
measured by calibration and usefulness. v1 is a single-user, backend-first system.

---

## System at a glance

Everything the system knows becomes an event on the bus. Services react at one of three speeds:
**Instant** (code, about 1 s), **Fast** (small LLM call, about 10 s) and **Deep** (multi-agent
workflow, streamed). Colour shows which kind of component it is.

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

    subgraph CLIENT["Client"]
        WEB["Web app<br/>dashboard, stock page, chat, approvals"]:::client
    end

    subgraph EDGE["Edge layer"]
        GW["API gateway<br/>REST, SSE, auth"]:::fast
        PUSH["Push gateway<br/>WebSocket, conflation"]:::instant
        CONV["Conversation service<br/>sessions, citations"]:::fast
    end

    subgraph ORCH["Orchestration"]
        COND["Conductor<br/>routes intent, pins snapshot"]:::deep
        TEMP["Temporal workflows<br/>deep analysis, chat turn, EOD, trade proposal"]:::deep
    end

    subgraph SRC["External sources"]
        BRK["Broker feed<br/>Angel One / Kite"]:::src
        NEWS["News and exchange filings"]:::src
        FLOW["Flows and deals<br/>FII/DII, F&O OI, bulk, ban list"]:::src
    end

    subgraph INGEST["Ingestion and real-time path"]
        TICK["Tick ingestor"]:::instant
        SCOUT["Scouts<br/>price, news, filings, flow"]:::fast
        STREAM["Stream engine<br/>bars, features, signals"]:::instant
    end

    BUS[("Redpanda event bus<br/>every fact is an event")]:::bus

    subgraph AGENTS["Agent layer, LLM-powered"]
        ANA["Analysts<br/>technical, fundamental, event, regime"]:::deep
        SKEP["Skeptic<br/>challenges and vetoes"]:::deep
        NARR["Narrator<br/>summaries and answers"]:::deep
    end

    subgraph CORE["Deterministic core, no LLM numbers"]
        QUANT["Quant core<br/>volatility, regime, quantile models, conformal"]:::instant
        BELIEF["Belief engine<br/>evidence to scenario probabilities"]:::instant
        AUD["Auditor<br/>scores past forecasts, updates reliability"]:::instant
    end

    subgraph TRADE["Trading path"]
        WARDEN["Risk Warden<br/>hard limits in code"]:::safe
        OMS["OMS<br/>order state machine, reconciliation, kill switch"]:::safe
        BROKER["SimBroker, then Kite"]:::safe
    end

    subgraph STORE["Storage"]
        PG[("TimescaleDB / Postgres<br/>ledger, bars, projections")]:::store
        RD[("Redis<br/>hot state, pub/sub")]:::store
        S3[("SeaweedFS (S3 API)<br/>raw payloads, replays")]:::store
        MLF[("MLflow<br/>model registry")]:::store
    end

    WEB <-->|REST| GW
    WEB <-->|WebSocket| PUSH
    GW --> CONV --> COND --> TEMP
    GW -->|commands| BUS

    BRK --> TICK --> BUS
    NEWS --> SCOUT
    FLOW --> SCOUT
    SCOUT --> BUS
    BUS --> STREAM --> BUS

    BUS --> ANA --> BUS
    TEMP --> ANA
    ANA --> SKEP --> BUS
    NARR --> CONV

    BUS --> QUANT --> BUS
    BUS --> BELIEF --> BUS
    BELIEF --> AUD --> BELIEF
    BELIEF --> NARR

    BELIEF --> WARDEN --> OMS --> BROKER
    GW -->|approval, kill switch| OMS

    BUS --> PG
    BELIEF --> RD --> PUSH
    SCOUT --> S3
    AUD --> MLF
```

| Colour | Meaning |
|---|---|
| Green | Instant: deterministic code, about 1 s |
| Amber | Fast: small bounded LLM call or API edge, about 10 s |
| Purple | Deep: multi-agent workflows, streamed to the UI |
| Pink | The event backbone |
| Blue | Storage |
| Red | Trading safety path |
| Slate | External data sources |

---

## How a belief is made

The loop that gives StockSense its character: evidence is weighted by how reliable its source has
been, the belief engine turns it into probabilities, forecasts are issued, and the Auditor scores
them once outcomes are known and feeds that back into the weights.

```mermaid
flowchart LR
    classDef a fill:#8b5cf6,stroke:#5b21b6,stroke-width:2px,color:#ffffff
    classDef b fill:#22c55e,stroke:#166534,stroke-width:2px,color:#ffffff
    classDef c fill:#0ea5e9,stroke:#075985,stroke-width:2px,color:#ffffff
    classDef d fill:#ef4444,stroke:#991b1b,stroke-width:2px,color:#ffffff

    E["Evidence<br/>from agents and quant signals"]:::a --> K["Skeptic<br/>checks sources, staleness, conflicts"]:::d
    K --> B["Belief engine<br/>weights evidence by reliability and regime"]:::b
    B --> F["Forecast<br/>scenario probabilities and conformal ranges"]:::b
    F --> O["Outcome known<br/>horizon matures"]:::c
    O --> A["Auditor<br/>Brier, CRPS, coverage"]:::b
    A -->|reliability weights| B
    B --> N{"Evidence conflicts<br/>or range too wide?"}:::d
    N -->|yes| X["No edge"]:::d
    N -->|no| U["Belief shown to user"]:::c
```

**Trading safety**: five gates, none of which an agent can bypass.

```mermaid
flowchart LR
    classDef g fill:#ef4444,stroke:#991b1b,stroke-width:2px,color:#ffffff
    classDef ok fill:#22c55e,stroke:#166534,stroke-width:2px,color:#ffffff

    P["Trade proposal"]:::ok --> G1["1. Skeptic veto"]:::g --> G2["2. Hard risk limits<br/>Risk Warden, in code"]:::g --> G3["3. Your approval"]:::g --> G4["4. Kill switch check"]:::g --> X["Order to broker"]:::ok --> G5["5. Reconciliation<br/>mismatch pauses trading"]:::g
```

---

## Technology stack

**Status key:** `In use` implemented and exercised · `Written` implemented, not yet verified live ·
`Provisioned` defined in Docker Compose or the lockfile, not yet used by application code ·
`Planned` decided in an ADR or phase doc, not in the codebase yet · `Decision` still open (ADR needed).
Versions come from `uv.lock` and the Compose file.

### Core platform

| Technology | Role | Version | Phase | Status |
|---|---|---|:-:|---|
| **Python** | Every service and package, strict typing | 3.11+ (dev 3.14) | 00 | In use |
| **uv** workspaces | Monorepo, reproducible lockfile | lockfile | 00 | In use |
| **FastAPI + Uvicorn** | REST, SSE, health and metrics endpoints | 0.141 / 0.53 | 01 | In use |
| **Pydantic v2** | Event schemas, API models, LLM structured output, settings | 2.13 | 01 | In use |
| **PyJWT** | Gateway auth | 2.14 | 02 | In use |
| **websockets** | Push gateway connections | 17.1 | 02 | In use |

### Data, events and storage

| Technology | Role | Version | Phase | Status |
|---|---|---|:-:|---|
| **Redpanda** (Kafka protocol) + **aiokafka** | Durable event bus | latest / 0.14 | 01 | In use |
| **PostgreSQL 16 + TimescaleDB** + **asyncpg** | Event ledger, hypertables, continuous aggregates | ha-pg16 / 0.31 | 01 | In use |
| **Redis** | Hot state, idempotency keys, pub/sub, locks | 7 / client 8.1 | 01 | In use |
| **SeaweedFS** (S3 API) + **boto3** | Raw payloads, recorded sessions, artifacts (replaced MinIO) | latest / 1.43 | 01 | In use |
| **pgvector** | Semantic search over news and filings (tables and cosine index exist; the embedder is a placeholder hashing function) | n/a | 05 | In use |
| SQL migrations | Schema evolution, 20 so far | ADR-0011 | 01 | In use |

### Market and alternative data

| Technology | Role | Version | Phase | Status |
|---|---|---|:-:|---|
| **Angel One SmartAPI** | Free default: instrument master, history, live ticks | 1.5.5 | 02 | Written (REST verified, WebSocket not) |
| **Zerodha Kite Connect** | Alternative data feed; order execution in Phase 08 | 5.2.2 | 02, 08 | Written |
| **nselib / jugaad-data** | Flows, deals, ban lists (unofficial; terms to verify) | 2.5.1 / 0.35 | 04 | Planned |
| News and filings sources | Event evidence | ADR-0010 | 05 | Planned |

### Quant and machine learning

| Technology | Role | Version | Phase | Status |
|---|---|---|:-:|---|
| **NumPy, SciPy, pandas** | Features, metrics, models | 2.x / 1.x / 3.0 | 03 | In use |
| **arch** | GARCH volatility | 8.0.0 | 03 | In use |
| **hmmlearn** | Gaussian HMM regimes with online filter | 0.3.3 | 03 | In use |
| In-house conformal and scoring | Split and adaptive conformal, pinball, CRPS, Brier, ECE | n/a | 03 | In use |
| **scikit-learn** | Gradient-boosted quantile models (ADR for the library choice still unwritten) | n/a | 03 | In use |
| **MLflow** | Experiment tracking, model registry, promotion gate | n/a | 03 | Planned |
| **Dagster** | Training, backfill and evaluation pipelines (Temporal covers orchestration today; an ADR should confirm skipping it) | n/a | 03 | Decision |
| statsmodels, MAPIE, scoringrules, PyMC | Evaluated or optional per TRD and ADR-0002 | n/a | 03+ | Decision |

### Agents, LLMs and workflows

| Technology | Role | Version | Phase | Status |
|---|---|---|:-:|---|
| **PydanticAI** | Agent framework named in ADR-0005. Not used: the agents are hand-written | n/a | 05 | Decision |
| **LiteLLM** | Named in ADR-0006 (still proposed). Not used: `packages/llm_client` is a hand-written OpenAI-compatible client with budgets, caching, redaction and recording | n/a | 05 | Decision |
| **Langfuse** | LLM traces and cost tracking | n/a | 05 | Planned |
| **Temporal** (Python SDK) | Durable workflows: deep analysis, EOD, trade proposal (chat turn and replay not built) | latest | 05, 06, 07 | In use |

### Observability, quality and delivery

| Technology | Role | Version | Phase | Status |
|---|---|---|:-:|---|
| **OpenTelemetry + Prometheus + Grafana** | Tick-to-screen tracing, RED metrics, dashboards | 1.44 / 0.26 / latest | 01 | Instrumented; backends Provisioned |
| **Ruff, mypy (strict)** | Lint, format, types | 0.16.8 / 2.3.1 | 00 | In use |
| **pytest, Hypothesis, pytest-cov** | Unit, component, property and replay tests | 9.1 / 6.168 | 00 | In use |
| testcontainers, locust or k6 | Integration and load tests | n/a | 03+ | Planned |
| **Docker Compose** | Local infrastructure | n/a | 01 | In use |
| **GitHub Actions + pre-commit** | CI and local hooks | n/a | 00 | In use |

Redpanda is BSL and TimescaleDB uses the Timescale License; both are fine for self-hosted personal
use. Pinning policy and licence notes: [`docs/adr/0002-pinned-stack-versions.md`](docs/adr/0002-pinned-stack-versions.md).
Container images currently use `latest` tags and should be pinned before any deployment.

---

## Stack by phase

What each phase adds. Phases come from the `docs/PHASE-XX-*.md` guides; the technology column is
inferred from each phase's scope, so check the phase doc before relying on it.

| Phase | Release | Builds | Technology it brings in |
|:-:|:-:|---|---|
| **00** | R0 | Research, ADRs, repo bootstrap | Python, uv, Ruff, mypy, pytest, GitHub Actions, pre-commit |
| **01** | R0 | Foundation | Docker Compose, Redpanda, Postgres/TimescaleDB, Redis, SeaweedFS, Pydantic, FastAPI, OpenTelemetry, replay harness |
| **02** | R0 | Real-time data | Angel One / Kite SDKs, WebSockets, stream engine, TimescaleDB hypertables, push and API gateways, Grafana |
| **03** | R1 | Uncertainty core | NumPy, SciPy, pandas, arch, hmmlearn, conformal prediction, quantile models, MLflow, Dagster |
| **04** | R1 | Belief layer and live screener | Evidence ledger, belief engine, nselib / jugaad-data flow scouts, reliability weights |
| **05** | R2 | Agents and chat | PydanticAI, LiteLLM, Langfuse, pgvector, Temporal, SSE streaming |
| **06** | R2 | Alerts and deep analysis | Temporal workflows, Sentinel, notification centre, portfolio sync |
| **07** | R3 | Risk, OMS, paper trading | Risk Warden, order state machine, SimBroker, approvals, kill switch |
| **08** | R4 | Live trading | Live order adapter (Angel One free path or Kite), reconciliation, compliance controls, runbooks |

---

## Roadmap

```mermaid
flowchart LR
    classDef done fill:#16a34a,stroke:#14532d,stroke-width:2px,color:#ffffff
    classDef current fill:#f59e0b,stroke:#92400e,stroke-width:3px,color:#1c1917
    classDef planned fill:#e2e8f0,stroke:#94a3b8,stroke-width:1px,color:#334155
    classDef release fill:#eef2ff,stroke:#6366f1,stroke-width:1px,color:#312e81

    subgraph R0["R0 - Plumbing"]
        direction LR
        P00["00<br/>Research and Bootstrap"]:::done --> P01["01<br/>Foundation"]:::current --> P02["02<br/>Real-time Data"]:::current
    end
    subgraph R1["R1 - Calibrated Core"]
        direction LR
        P03["03<br/>Uncertainty Core"]:::current --> P04["04<br/>Belief Layer"]:::current
    end
    subgraph R2["R2 - Finance Bot"]
        direction LR
        P05["05<br/>Agents and Chat"]:::current --> P06["06<br/>Alerts and Deep Analysis"]:::current
    end
    subgraph R3["R3 - Paper Trading"]
        P07["07<br/>Risk, OMS, Paper Trading"]:::current
    end
    subgraph R4["R4 - Live Trading"]
        P08["08<br/>Live Trading"]:::planned
    end

    R0 --> R1 --> R2 --> R3 --> R4

    class R0,R1,R2,R3,R4 release
```

Green is done, amber is partly built (see Project status), grey is not started. Phases are not skippable: each one's output is
the next one's prerequisite.

| Release | Demo at the end |
|:-:|---|
| **R0** | Live NSE prices streaming into a test page; bars stored in TimescaleDB |
| **R1** | Calibrated forecasts and beliefs with traceable evidence and a live screener |
| **R2** | Chat analyst, agents, alerts and durable deep analysis |
| **R3** | Policy-driven trade proposals, risk checks, approval cards, simulated fills |
| **R4** | An approved proposal places a real, small order through Kite and reconciles |

---

## Project status

*Last reviewed: 2026-11-16. The full, itemised list of what the docs specify and the code does not
yet deliver is in [`REMAINING-WORK.md`](docs/archive/REMAINING-WORK.md).*

The code today is a **single-user, end-of-day, batch** system on top of a **real-time ingestion path
that has never received a live tick**. The docs describe a continuous, event-driven, multi-tenant
system; most of that target is not built yet.

| Phase | Status | Notes |
|:-:|---|---|
| 00 | Done | Constraints verified, ADRs accepted, monorepo, CI. V15 to V18 and V20 still have no named owner |
| 01 | Part A built, Part B started | Platform code is built. Tenancy foundation started 2026-11-16: platform and tenant schemas, `tenant_id` and forced row-level security on every tenant table, roles, `packages/tenancy`, repositories take a tenant context, and an isolation suite proved against real Postgres. Not built: registration and login, `packages/security` (Argon2, JWT, encryption), quotas, audit-log writer, tenant service. The services still connect as a superuser, which bypasses RLS, so isolation is not yet enforced at runtime |
| 02 | Built, unverified | The live feed has never delivered a tick, so latency, recorded sessions and dynamic subscription are unverified. Tenant-aware feed not built |
| 03 | Mostly built (offline) | Features, baselines, GARCH, HMM, conformal, quantile GBM, forecast issue and resolve, Auditor, promotion gate, calibration API and page. The GBM does not beat EWMA-normal, so the gate keeps EWMA-normal. Online regime filter, nowcast, Dagster and an MLflow registry are not built |
| 04 | Largely built as a batch job | Evidence producers, LR tables, belief update, no-edge, reliability, tempering, screener, evidence endpoint. No event-driven belief engine service, no ranking service, no flow scout, no projection tables. Beliefs are only marginally better than model-only at 1 session and worse at 20 |
| 05 | Guardrails built, no model ever called | LLM client with budgets, caching, redaction and recording; quote and numeric validation; Conductor rules; Event Analyst and LLM Skeptic (not wired); News Scout (no feed configured); pgvector tables; chat over SSE. No LLM key is configured, no filings scout, no Fundamental or Regime analyst, no agent tools package, no prompts or evals directories |
| 06 | Partly built | Temporal with DeepAnalysis (3 of 7 stages), Eod and TradeProposal workflows; Sentinel in the EOD batch; WebSocket alert channel. No ChatTurn or Replay workflow, no portfolio sync, no notification centre CRUD |
| 07 | Built for paper, single user | Policy, Risk Warden (12 rules), OMS state machine, SimBroker, kill switch, reconciliation, paper and replay reports. The 20-session paper period has not run: no proposal clears the entry threshold |
| 08 | Guards and docs only | Live guards, an order adapter that avoids duplicates, update ledger, pre-session checklist, compliance register, 5 runbooks. Nothing is connected to a live account; all of Gate B is open |

**Verified:** lint, typecheck and the test suite pass (778 passed and 7 skipped on 2026-11-16; the skips are Temporal integration tests that need a local server); Docker infra,
migrations 0001 to 0020 and topics apply cleanly; Angel One login and historical data work over REST;
the Nifty 50 backfill holds 12,550 daily and 451,800 one-minute bars; the EOD cycle, calibration,
Sentinel, trading replay and paper reports have been run against stored bars; a worker killed
mid-analysis resumes on a real Temporal server.

**Not yet verified:**

- **Live tick feed.** The Angel One WebSocket connects and is then closed by the server. Cause unknown.
- Dev dashboard, dynamic subscription, tick-to-push latency and feed-status behaviour against real ticks.
- Minute bars against an independent broker source.
- **Zero market sessions recorded.** Phase 03 intraday work needs five.
- **Any real LLM call.** No model key is configured; answer quality, extraction accuracy and cost are unmeasured.
- **Any live order.** No live broker account has been used.

Itemised checklists: [`PHASE-02`](docs/PHASE-02-realtime-data.md) §9 and §14,
[`PHASE-03`](docs/PHASE-03-uncertainty-core.md) §14, and [`REMAINING-WORK.md`](docs/archive/REMAINING-WORK.md).

### Runtime services

| Service | Path | Port | Role | Status |
|---|---|:-:|---|---|
| Tick ingest | `services/tick_ingest` | 8002 | Broker auth, WebSocket feed, normalisation, gap detection | Written; feed unverified |
| Stream engine | `services/stream_engine` | 8001 | Bars, streaming features, signals | Written, tested |
| Push gateway | `services/push` | 8003 | Sessions, conflation, WebSocket fan-out | Written, tested |
| API gateway | `services/gateway` | 8004 | JWT auth, `/v1` REST API | Written, tested |
| Price scout | `services/scouts/price` | n/a | Instrument sync, backfill, corporate actions | Run against live REST |
| Auditor | `services/auditor` | n/a | EOD cycle: features, forecasts, beliefs, resolution, Sentinel, trading jobs | Written, run against stored bars |
| News scout | `services/scouts/news` | n/a | RSS ingest, dedup, tagging, chunking, embedding | Written; no feed configured |
| Temporal worker | `backend/workflows` | n/a | DeepAnalysis, Eod and TradeProposal workflows | Run against a real Temporal server |

---

## Repository layout

The repository is split into a Python **backend** and a React **frontend**. The root holds only
the shared entry points (`Makefile`, docs, deployment infra).

| Path | Contents |
|---|---|
| `backend/` | Everything Python, one uv workspace (`backend/pyproject.toml`, `backend/uv.lock`) |
| `backend/packages/` | Shared libraries: `schemas`, `domain`, `clock`, `events`, `data_access`, `config`, `observability`, `market_data`, `quant`, `belief`, `agents`, `alerts`, `trading`, `documents`, `llm_client`, `tenancy` |
| `backend/services/` | Runtime services: `gateway` (REST/SSE API), `push` (WebSocket), `tick_ingest`, `stream_engine`, `auditor`, `scouts/*`, `sample` |
| `backend/workflows/`, `backend/pipelines/` | Temporal workflows; `pipelines/` (Dagster) is empty and may be skipped in favour of Temporal |
| `backend/replay/` | Deterministic replay and backtest harness, reports, model registry |
| `backend/migrations/`, `backend/scripts/`, `backend/topics.yaml`, `backend/universes/` | SQL migrations, operator scripts, Kafka topics, universe lists |
| `backend/tests/` | Cross-service unit, replay, integration, property, fault and load suites |
| `frontend/` | The product web app (React + Vite + TypeScript) |
| `tools/dev-dashboard/` | Plain-JS feed-debugging dashboard (not the product UI) |
| `infra/` | Docker Compose, Grafana, Prometheus, OTel collector configs |
| `docs/` | PRD, architecture, TRD, phase guides, ADRs, runbooks |

Common commands (run from the repository root): `make setup` / `make test` / `make run` for the
backend, `make fe-install` / `make fe-dev` / `make fe-build` for the frontend, `make check` for
everything CI runs. Docker images for backend services build with `backend/` as the build context.

---

## Getting started

Prerequisites: Python 3.11+, [uv](https://docs.astral.sh/uv/), Docker with Compose.

```bash
cp .env.example .env     # fill in broker credentials; never commit .env
make setup               # install the workspace
make run                 # start infra, apply migrations, create topics, start services
make status              # service health (make stop shuts them down)
```

| Command | Purpose |
|---|---|
| `make lint` | Ruff check and format check |
| `make typecheck` | mypy in strict mode |
| `make test` | Full pytest suite |
| `make down` / `make reset` | Stop infra / recreate infra volumes |

Engineering rules and the per-phase workflow are in [`CONTRIBUTING.md`](CONTRIBUTING.md).

---

## Documentation

| Document | Purpose |
|---|---|
| [`docs/README.md`](docs/README.md) | Project guide, document map, glossary |
| [`docs/PRD.md`](docs/PRD.md) | Vision, features, acceptance criteria, success metrics |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | System design, flows, belief engine, trading safety |
| [`docs/TRD.md`](docs/TRD.md) | Service specs, schemas, APIs, algorithms, non-functional targets |
| `docs/PHASE-00` to `PHASE-08` | Per-phase goals, steps, acceptance criteria, outcome logs |
| [`docs/adr/`](docs/adr/) | Architecture decision records |
| [`docs/research/`](docs/research/) | Verified findings on brokers, exchange data, regulation, tooling |

---

<div align="center">

**Disclaimer.** StockSense is a personal research and learning project. Its outputs are not
investment advice, and trading involves risk of loss.

</div>
