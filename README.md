<div align="center">

# StockSense

**A real-time, multi-agent finance analyst for Indian equities.**
It analyses the market as it moves, models uncertainty explicitly, reasons from traceable
evidence, and scores its own past forecasts to learn how much to trust itself.

[![CI](https://github.com/prajwal-priyadarshan/StockSense-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/prajwal-priyadarshan/StockSense-AI/actions/workflows/ci.yml)
![Phase](https://img.shields.io/badge/Phase-02%20Real--time%20Data-f59e0b?style=flat-square)
![Status](https://img.shields.io/badge/Status-Pre--alpha-lightgrey?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Not investment advice](https://img.shields.io/badge/Not-Investment%20Advice-ef4444?style=flat-square)

</div>

---

## Contents

1. [Overview](#1-overview)
2. [Project status](#2-project-status)
3. [Product capabilities](#3-product-capabilities)
4. [Design principles](#4-design-principles)
5. [Architecture](#5-architecture)
6. [Technology stack](#6-technology-stack)
7. [Build roadmap](#7-build-roadmap)
8. [Repository layout](#8-repository-layout)
9. [Getting started](#9-getting-started)
10. [Documentation](#10-documentation)
11. [Disclaimer](#11-disclaimer)

---

## 1. Overview

StockSense is a personal, single-user finance bot for NSE/BSE-listed stocks. It tells you not only
**what** it thinks about a stock, but **how sure it is**, **why**, and **how reliable it has been
before**.

It combines live market data, filings, news and institutional flows through a team of specialised
agents, converts everything into traceable evidence, maintains a calibrated belief about each stock,
and says "no edge" when the evidence does not support a view.

**Why it exists.** Most AI finance tools return a single confident verdict, let LLMs generate
numbers, never check whether their past confidence matched reality, are built around US data, and
update end-of-day rather than continuously. StockSense is designed against each of those failures.

**What it is not.** It does not promise returns or try to beat the market, it is not a
high-frequency trading system, and it is not a multi-user SaaS. Success is measured by calibration
and usefulness. v1 is backend-first with a functional (not polished) UI.

---

## 2. Project status

*Last reviewed: 2026-10-06.* The project is built phase by phase; phases are not skippable.

| Phase | Name                    | Status                | Notes                                                                                 |
|:-----:|-------------------------|-----------------------|---------------------------------------------------------------------------------------|
| 00    | Research and bootstrap  | Done                  | Constraints verified, ADRs accepted, monorepo, CI, conventions                        |
| 01    | Foundation              | Code-complete         | 7 shared packages, migrations, event plumbing, replay harness, sample service         |
| 02    | Real-time data          | **Current**           | Code-complete; live feed unverified (see below)                                       |
| 03    | Uncertainty core        | Early work, offline   | `packages/quant` built and tested; blocked on recorded sessions                       |
| 04    | Belief layer            | Not started           |                                                                                       |
| 05    | Agents and chat         | Not started           | LLM gateway undecided (ADR-0006 proposed); `packages/llm_client` is empty             |
| 06    | Alerts and deep analysis| Not started           |                                                                                       |
| 07    | Risk, OMS, paper trading| Not started           |                                                                                       |
| 08    | Live trading            | Not started           |                                                                                       |

### What is verified

- `make lint`, `make typecheck` and `make test` pass (456 tests as of 2026-10-05).
- Docker infrastructure comes up clean; migrations (0001–0012) and topics apply.
- All four runtime services (`tick_ingest`, `stream_engine`, `push`, `gateway`) start and report ready.
- Angel One login and historical data work through the configured REST host.
- Historical backfill for the Nifty 50 universe: 12,550 daily bars (about one year) and
  451,800 one-minute bars (about 30 days) in TimescaleDB, de-duplicated by unique `(symbol, bar_start)` keys.

### What is not yet verified

- **Live tick feed.** The Angel One WebSocket connects and is then closed by the server. The first
  live-session check (2026-10-06, 09:16 IST) failed the same way. The cause is unknown.
- Consequently the live dev dashboard, dynamic subscription, tick-to-push latency (p95) and
  feed-status behaviour have not been exercised against real ticks.
- Minute bars have not been compared against an independent broker source.
- **Zero market sessions recorded.** Phase 03 requires at least five; the earliest possible date
  is about 2026-10-12, and only if the feed works.

Exact itemised checklists are in [`docs/PHASE-02-realtime-data.md`](docs/PHASE-02-realtime-data.md)
§9 and §14 and [`docs/PHASE-03-uncertainty-core.md`](docs/PHASE-03-uncertainty-core.md) §14.

---

## 3. Product capabilities

The target product (see [`docs/PRD.md`](docs/PRD.md)) once all phases are complete:

| Capability                | What it gives you                                                                                          | Phase |
|---------------------------|-------------------------------------------------------------------------------------------------------------|:-----:|
| Live dashboard and screener | Watchlist with live prices and belief summaries; screener for belief shifts and unusual activity         | 02–04 |
| Belief state per stock    | Scenario probabilities (e.g. Re-rating / Range-bound / De-rating), forecast ranges per horizon, regime      | 03–04 |
| Evidence and provenance   | Every number links to its evidence, source, time and what would falsify it                                  | 04    |
| Skeptic and "no edge"     | An adversarial agent challenges conclusions; the system states plainly when it has no reliable view         | 04–05 |
| Chat analyst              | Natural-language questions with streamed, evidence-cited answers; numbers only from deterministic services  | 05    |
| Alerts                    | Rule-based alerts on belief, regime and evidence changes, de-duplicated and rate-limited                    | 06    |
| Deep analysis             | Durable multi-stage workflow: data, analysts, skeptic, belief update, narrative                             | 06    |
| Calibration transparency  | Reliability diagrams, interval coverage, Brier and CRPS over rolling windows                                | 03–04 |
| Trade proposals           | Proposals with rationale and risk checks; explicit approval required; kill switch; paper trading first      | 07    |
| Live trading              | Small, reconciled orders through Zerodha Kite, gated by compliance review                                   | 08    |
| Replay and backtest       | Any recorded period replays to byte-identical outputs; models are promoted only on replay evidence          | 01+   |

---

## 4. Design principles

| Principle                          | Meaning                                                                                  |
|------------------------------------|------------------------------------------------------------------------------------------|
| Code computes, LLMs interpret      | No LLM output is ever used as a number in a calculation                                  |
| Injected clock                     | The system clock is never read directly; everything goes through `Clock`                 |
| Idempotent consumers               | Processing the same event twice is harmless                                              |
| Bitemporal facts                   | Every stored fact has `valid_time` and `known_time`, so there is no look-ahead bias      |
| Pinned snapshots                   | Every workflow run pins a data snapshot; all agents in a run see the same data           |
| Honest uncertainty                 | Ranges and probabilities come before directional words; "no edge" is a valid answer      |
| Nothing irreversible unapproved    | Trades need explicit approval; risk limits live in code and no agent can override them   |
| Small, reviewed changes            | One logical change per commit or PR                                                      |

---

## 5. Architecture

StockSense is event-driven end to end. Everything the system knows becomes an event on the bus, and
services react independently at one of three speeds: **Instant** (deterministic code, every tick),
**Fast** (small LLM call, event-triggered) and **Deep** (full multi-agent workflow, on demand).
Full detail: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

```mermaid
flowchart LR
    classDef instant fill:#22c55e,stroke:#166534,stroke-width:2px,color:#ffffff
    classDef fast fill:#f59e0b,stroke:#92400e,stroke-width:2px,color:#1c1917
    classDef deep fill:#8b5cf6,stroke:#5b21b6,stroke-width:2px,color:#ffffff
    classDef store fill:#0ea5e9,stroke:#075985,stroke-width:2px,color:#ffffff
    classDef client fill:#111827,stroke:#374151,stroke-width:2px,color:#ffffff

    WEB["Web app"]:::client
    GW["API gateway (Fast)"]:::fast
    PUSH["Push gateway (Instant)"]:::instant
    BUS[("Redpanda<br/>event bus")]:::store
    TICK["Tick ingestor (Instant)"]:::instant
    STREAM["Stream engine (Instant)"]:::instant
    AGENTS["Scouts, Analysts, Skeptic<br/>LLM agents (Fast / Deep)"]:::deep
    BELIEF["Belief engine (Instant)<br/>deterministic, no LLM numbers"]:::instant
    STORE[("Redis, TimescaleDB<br/>Postgres ledger, MinIO")]:::store

    WEB <-->|REST snapshot| GW
    WEB <-->|WebSocket| PUSH
    TICK --> BUS
    BUS --> STREAM --> BUS
    BUS --> AGENTS --> BUS
    BUS --> BELIEF --> BUS
    BELIEF --> STORE
    STORE --> PUSH
```

Legend: green = Instant (code, about 1 s), amber = Fast (small LLM, about 10 s), purple = Deep
(multi-agent workflow), blue = storage and bus.

### Runtime services

| Service         | Path                          | Port | Role                                                        | Status           |
|-----------------|-------------------------------|:----:|-------------------------------------------------------------|------------------|
| Tick ingest     | `services/tick_ingest`        | 8002 | Broker auth, WebSocket feed, normalisation, gap detection   | Written; live feed unverified |
| Stream engine   | `services/stream_engine`      | 8001 | Bar building, streaming features, signal detection          | Written, tested  |
| Push gateway    | `services/push`               | 8003 | Sessions, conflation, WebSocket fan-out to clients          | Written, tested  |
| API gateway     | `services/gateway`            | 8004 | JWT auth and the `/v1` REST API                             | Written, tested  |
| Price scout     | `services/scouts/price`       | n/a  | Instrument sync, daily/minute backfill, corporate actions   | Run against live REST |
| Sample service  | `services/sample`             | n/a  | Reference service for the platform conventions              | Done             |

---

## 6. Technology stack

Status key: **In use** = implemented and exercised; **Written** = implemented, not yet verified live;
**Provisioned** = defined in Docker Compose or the lockfile but not yet used by application code;
**Planned** = decided in an ADR or phase doc, not in the codebase yet. Versions come from `uv.lock`
and `infra/compose/docker-compose.infra.yml`.

### 6.1 Language, services and validation

| Concern              | Technology                         | Version          | Status  | Used for                                                  |
|----------------------|------------------------------------|------------------|---------|-----------------------------------------------------------|
| Language             | Python                             | 3.11+ (dev: 3.14)| In use  | All services and packages                                 |
| Package management   | uv workspace                       | lockfile-pinned  | In use  | Monorepo of `packages/*`, `services/*`, `replay`          |
| Web framework        | FastAPI + Uvicorn                  | 0.141 / 0.53     | In use  | Service health, readiness, metrics and the gateway API    |
| Validation, settings | Pydantic v2, pydantic-settings     | 2.13 / 2.15      | In use  | Event schemas, API models, typed configuration            |
| Auth                 | PyJWT                              | 2.14             | In use  | Gateway JWT sessions                                      |
| HTTP client          | httpx                              | 0.28             | In use  | Internal and test HTTP calls                              |
| WebSockets           | websockets                         | 17.1             | In use  | Push gateway client connections                           |

### 6.2 Market data and brokers

| Concern              | Technology                         | Version          | Status  | Used for                                                  |
|----------------------|------------------------------------|------------------|---------|-----------------------------------------------------------|
| Market data (default)| Angel One SmartAPI (`smartapi-python`) | 1.5.5        | Written | Free instrument master, historical candles and live ticks; TOTP login. REST verified, WebSocket feed not |
| Market data (option) | Zerodha Kite Connect (`kiteconnect`)   | 5.2.2        | Written | Same provider seam (`MARKET_DATA_PROVIDER=kite`); paid market-data plan; target broker for Phase 08 |
| Provider abstraction | `packages/market_data`             | n/a              | In use  | Provider-neutral interface (ADR-0012)                     |

### 6.3 Data and messaging infrastructure

All defined in `infra/compose/docker-compose.infra.yml` and started with `make up`.

| Concern              | Technology                         | Image / client            | Status       | Used for                                           |
|----------------------|------------------------------------|---------------------------|--------------|----------------------------------------------------|
| Event bus            | Redpanda (Kafka protocol)          | `redpanda:latest`, `aiokafka` 0.14 | In use | Durable event log; "Kafka" means the wire protocol |
| Bus UI               | Redpanda Console                   | `redpanda/console:latest` | Provisioned  | Topic inspection                                   |
| Relational and time-series | PostgreSQL 16 + TimescaleDB  | `timescaledb-ha:pg16`, `asyncpg` 0.31 | In use | Event ledger, hypertables, continuous aggregates, bars, watchlists |
| Cache and pub/sub    | Redis                              | `redis:7`, `redis-py` 8.1 | In use       | Idempotency keys, feed status, live pub/sub        |
| Object store         | MinIO (S3 API)                     | `minio:latest`, `boto3` 1.43 | Provisioned  | Raw payloads and recorded sessions; the recorder's bucket check got a 404 on 2026-10-06 (uninvestigated) |
| Migrations           | Plain SQL files + runner script    | `infra/migrations/0001–0012` | In use    | Schema evolution (ADR-0011)                        |
| Vector search        | pgvector                           | n/a                       | Planned      | Embedding retrieval for news and filings          |

### 6.4 Quantitative and machine-learning core

| Concern              | Technology                         | Version          | Status  | Used for                                                  |
|----------------------|------------------------------------|------------------|---------|-----------------------------------------------------------|
| Numerics             | NumPy, SciPy, pandas               | 2.x / 1.x / 3.0  | In use  | Features, metrics, models                                 |
| Volatility           | `arch` (GARCH(1,1))                | 8.0.0            | In use  | Horizon variance and quantiles; fails loudly on non-convergence |
| Regime model         | `hmmlearn` (Gaussian HMM)          | 0.3.3            | In use  | Calm / Trending / Stressed regimes with a past-only online filter |
| Calibration          | In-house conformalized quantile regression | n/a      | In use  | Finite-sample split-conformal interval adjustment         |
| Scoring              | In-house pinball, CRPS, Brier, ECE | n/a              | In use  | Forecast evaluation and Auditor metrics                   |
| Evaluation           | Walk-forward harness               | n/a              | In use  | Baselines vs GARCH on historical data                     |
| Gradient-boosted quantile models | LightGBM or scikit-learn (undecided) | n/a    | Planned | Primary distribution model; needs an ADR                  |
| Experiment tracking  | MLflow                             | n/a              | Planned | Model registry and promotion gate                         |
| Batch pipelines      | Dagster                            | n/a              | Planned | Learning and backfill pipelines (`pipelines/` is empty)   |

### 6.5 Agents, LLMs and workflows

| Concern              | Technology                         | Status   | Notes                                                              |
|----------------------|------------------------------------|----------|--------------------------------------------------------------------|
| Agent framework      | PydanticAI                         | Planned  | ADR-0005 accepted                                                  |
| LLM gateway          | LiteLLM                            | Planned  | ADR-0006 still proposed; provider and model for v1 not finalised   |
| LLM observability    | Langfuse                           | Planned  | Cost and trace tracking per run                                    |
| Durable workflows    | Temporal                           | Provisioned | `temporalio/auto-setup` and UI in Compose; workflows start in Phase 05–06 |

### 6.6 Observability, quality and delivery

| Concern              | Technology                         | Version          | Status       | Used for                                           |
|----------------------|------------------------------------|------------------|--------------|----------------------------------------------------|
| Tracing and metrics  | OpenTelemetry, `prometheus-client` | 1.44 / 0.26      | In use (instrumented) | Tick-to-screen tracing, RED metrics        |
| Collector, TSDB      | OTel Collector, Prometheus         | `latest` images  | Provisioned  | Telemetry collection and storage                   |
| Dashboards           | Grafana                            | `latest` image   | Provisioned  | `platform.json`, `realtime-latency.json`           |
| Lint and format      | Ruff                               | 0.16.8           | In use       | `make lint`                                        |
| Type checking        | mypy (strict)                      | 2.3.1            | In use       | `make typecheck`                                   |
| Testing              | pytest, Hypothesis, pytest-cov     | 9.1 / 6.168      | In use       | Unit, component, property and replay tests         |
| Hooks and CI         | pre-commit, GitHub Actions         | n/a              | In use       | `.pre-commit-config.yaml`, `.github/workflows/ci.yml` |
| Containers           | Docker Compose                     | n/a              | In use       | Local infrastructure                               |
| Client               | Vanilla HTML and JS dev dashboard  | n/a              | Written      | `web/dev-dashboard`; a full web app comes later    |

Pinning policy and licence notes (Redpanda is BSL and TimescaleDB uses the Timescale License; both
are fine for self-hosted personal use) are recorded in
[`docs/adr/0002-pinned-stack-versions.md`](docs/adr/0002-pinned-stack-versions.md). `latest`
container tags are used today and should be pinned before any deployment.

---

## 7. Build roadmap

Each phase has its own guide (`docs/PHASE-XX-*.md`) with goals, steps, acceptance criteria and an
outcome log. Each phase's output is the next phase's prerequisite.

```mermaid
flowchart LR
    classDef done fill:#16a34a,stroke:#14532d,stroke-width:2px,color:#ffffff
    classDef current fill:#f59e0b,stroke:#92400e,stroke-width:3px,color:#1c1917
    classDef planned fill:#e2e8f0,stroke:#94a3b8,stroke-width:1px,color:#334155
    classDef release fill:#eef2ff,stroke:#6366f1,stroke-width:1px,color:#312e81

    subgraph R0["R0 - Plumbing"]
        direction LR
        P00["00<br/>Research and Bootstrap"]:::done --> P01["01<br/>Foundation"]:::done --> P02["02<br/>Real-time Data"]:::current
    end
    subgraph R1["R1 - Calibrated Core"]
        direction LR
        P03["03<br/>Uncertainty Core"]:::planned --> P04["04<br/>Belief Layer"]:::planned
    end
    subgraph R2["R2 - Finance Bot"]
        direction LR
        P05["05<br/>Agents and Chat"]:::planned --> P06["06<br/>Alerts and Deep Analysis"]:::planned
    end
    subgraph R3["R3 - Paper Trading"]
        P07["07<br/>Risk, OMS, Paper Trading"]:::planned
    end
    subgraph R4["R4 - Live Trading"]
        P08["08<br/>Live Trading"]:::planned
    end

    R0 --> R1 --> R2 --> R3 --> R4

    class R0,R1,R2,R3,R4 release
```

Green = done, amber = current, grey = planned.

| Release | Phases | Demo at the end                                                                     |
|:-------:|:------:|-------------------------------------------------------------------------------------|
| R0      | 00–02  | Live NSE prices streaming into a test page; bars stored in TimescaleDB              |
| R1      | 03–04  | Calibrated forecasts and beliefs with traceable evidence and a live screener        |
| R2      | 05–06  | Chat analyst, agents, alerts and durable deep analysis                              |
| R3      | 07     | Policy-driven trade proposals, risk checks, approval cards, simulated fills         |
| R4      | 08     | An approved proposal places a real, small order through Kite and reconciles         |

### Per-phase development loop

```mermaid
flowchart TD
    classDef doc fill:#8b5cf6,stroke:#5b21b6,stroke-width:2px,color:#ffffff
    classDef step fill:#3b82f6,stroke:#1e40af,stroke-width:2px,color:#ffffff
    classDef gate fill:#ef4444,stroke:#991b1b,stroke-width:2px,color:#ffffff

    A["Read the phase guide<br/>docs/PHASE-XX-*.md"]:::doc --> B["Implement the phase scope"]:::step
    B --> C{"Significant technical<br/>decision?"}:::gate
    C -- yes --> D["Write an ADR in docs/adr/<br/>before implementing"]:::doc --> B
    C -- no --> E["make lint && make typecheck && make test"]:::step
    E --> F{"All green?"}:::gate
    F -- no --> B
    F -- yes --> G["Fill in the phase outcome log"]:::doc
    G --> H["Small, reviewed PR<br/>(one logical change)"]:::step
    H --> I["Merge to main<br/>(CI must stay green)"]:::step
    I --> J["Next phase unlocked"]:::doc
```

---

## 8. Repository layout

| Path          | Contents                                                                                           |
|---------------|----------------------------------------------------------------------------------------------------|
| `docs/`       | PRD, architecture, TRD, phase guides, ADRs, research notes                                         |
| `packages/`   | Shared libraries: `schemas`, `domain`, `clock`, `events`, `data_access`, `config`, `observability`, `market_data`, `quant`, `llm_client` (empty) |
| `services/`   | Runtime services: `tick_ingest`, `stream_engine`, `push`, `gateway`, `scouts/price`, `sample`      |
| `replay/`     | Deterministic replay and backtest harness, session recorder                                        |
| `infra/`      | Docker Compose, SQL migrations, topics, Grafana, Prometheus, OTel, helper scripts                  |
| `web/`        | Browser client (currently the dev dashboard)                                                       |
| `workflows/`  | Temporal workflow definitions (empty until Phase 05–06)                                            |
| `pipelines/`  | Dagster batch pipelines (empty until Phase 03+)                                                    |
| `tests/`      | Unit, integration, replay, property, fault and load test suites                                    |

---

## 9. Getting started

**Prerequisites:** Python 3.11+, [uv](https://docs.astral.sh/uv/), Docker with Compose.

```bash
cp .env.example .env     # then fill in broker credentials (never commit .env)
make setup               # install the workspace
make run                 # start infra (Docker Compose), apply migrations, create topics, start services
make status              # service health (make stop shuts them down)
```

| Command          | Purpose                                                  |
|------------------|----------------------------------------------------------|
| `make lint`      | Ruff check and format check                              |
| `make typecheck` | mypy in strict mode                                      |
| `make test`      | Full pytest suite                                        |
| `make down`      | Stop local infrastructure                                |
| `make reset`     | Tear down and recreate local infrastructure volumes      |

Broker credentials are read from environment variables; see `.env.example` for the full list.
Contribution rules are in [`CONTRIBUTING.md`](CONTRIBUTING.md).

---

## 10. Documentation

| Document                                   | Purpose                                                          |
|--------------------------------------------|------------------------------------------------------------------|
| [`docs/README.md`](docs/README.md)         | Project guide, document map and glossary                         |
| [`docs/PRD.md`](docs/PRD.md)               | Vision, users, features, acceptance criteria, success metrics    |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | System design, components, data flows, safety                |
| [`docs/TRD.md`](docs/TRD.md)               | Service specs, schemas, APIs, algorithms, non-functional targets |
| `docs/PHASE-00` to `PHASE-08`              | Per-phase goals, steps, acceptance criteria, outcome logs        |
| [`docs/adr/`](docs/adr/)                   | Architecture decision records (12 so far)                        |
| [`docs/research/`](docs/research/)         | Verified findings on brokers, exchange data, regulation, tooling |

---

## 11. Disclaimer

StockSense is a personal research and learning project. Its outputs are not investment advice.
Trading involves risk of loss. Nothing in this repository is a recommendation to buy or sell any
security.
