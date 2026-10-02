# StockSense

A real-time, multi-agent finance bot for Indian equities that analyses the market as it moves,
models uncertainty explicitly, reasons from traceable evidence, and learns from scoring its own
past forecasts.

[![CI](https://github.com/prajwal-priyadarshan/StockSense-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/prajwal-priyadarshan/StockSense-AI/actions/workflows/ci.yml)
![Phase](https://img.shields.io/badge/Phase-02%20Real--time%20Data-f59e0b?style=flat-square)
![Status](https://img.shields.io/badge/Status-Pre--alpha%20(no%20live%20services)-lightgrey?style=flat-square)
![Not investment advice](https://img.shields.io/badge/Not-Investment%20Advice-ef4444?style=flat-square)

This repository is being built **phase by phase** against the plan in **[`docs/`](docs/README.md)**.
Start there — it indexes the PRD, architecture, technical requirements, and the phase-00-through-08
build plan this README summarises.

---

## Where the project is right now

**Phase 02 — Real-time Data** is code-complete. Phases 00 (research, ADRs, repo bootstrap) and 01
(foundation) are fully closed out / code-complete.

| | |
|---|---|
| ✅ Done | Phase 00 — all constraints verified, all required ADRs accepted, monorepo skeleton, CI, conventions |
| ✅ Code-complete | Phase 01 — 7 shared packages, DB migrations, event plumbing, replay harness v0, a sample service — covered by the **396 unit/component tests passing** (`make lint && make typecheck && make test`), but never run against real infra (`make up`) |
| 🟡 In progress | Phase 02 — instrument sync, historical backfill, tick ingestion, stream engine (bars + features + signals), push gateway + relay, API gateway v0, dev dashboard, a scheduled session recorder — all written and covered by the same 396 tests, and every wiring gap (push relay, live feature set, universe/watchlist subscription, tick-to-push latency metric) is closed. **Still unverified against a live tick feed** — real Angel One credentials are configured (login/historical verified live per `docs/research/angel-one.md`) and Docker infra is confirmed working (`make up`/`migrate`/`topics`), but as of this update (2026-10-02, an NSE holiday) nothing has run against a live feed, and zero live sessions have been recorded (Phase 03 needs ≥5 before it can start; a cron job is now in place to start capturing them going forward). |
| ⚪ Not started | Phases 03–08 — forecasting, belief engine, chat, alerts, trading |

No runtime service is live and no data is flowing yet — see
[`docs/PHASE-01-foundation.md`](docs/PHASE-01-foundation.md) §9/§14 and
[`docs/PHASE-02-realtime-data.md`](docs/PHASE-02-realtime-data.md) §9/§14 for the exact, itemised
verified-vs-pending list.

## The build plan, phase by phase

Each phase has its own README (`docs/PHASE-XX-*.md`) with goals, steps, acceptance criteria, and
an outcome log. Phases are **not skippable** — each one's output is the next one's prerequisite.

```mermaid
flowchart LR
    classDef done fill:#16a34a,stroke:#14532d,stroke-width:2px,color:#ffffff
    classDef current fill:#f59e0b,stroke:#92400e,stroke-width:3px,color:#1c1917
    classDef planned fill:#e2e8f0,stroke:#94a3b8,stroke-width:1px,color:#334155
    classDef release fill:#eef2ff,stroke:#6366f1,stroke-width:1px,color:#312e81

    subgraph R0["🔌 R0 · Plumbing"]
        direction LR
        P00["Phase 00<br/>Research & Bootstrap"]:::done --> P01["Phase 01<br/>Foundation"]:::done --> P02["Phase 02<br/>Real-time Data"]:::current
    end
    subgraph R1["📊 R1 · Calibrated Core"]
        direction LR
        P03["Phase 03<br/>Uncertainty Core"]:::planned --> P04["Phase 04<br/>Belief Layer"]:::planned
    end
    subgraph R2["💬 R2 · Finance Bot"]
        direction LR
        P05["Phase 05<br/>Agents & Chat"]:::planned --> P06["Phase 06<br/>Alerts & Deep Analysis"]:::planned
    end
    subgraph R3["📝 R3 · Paper Trading"]
        P07["Phase 07<br/>Risk, OMS, Paper Trading"]:::planned
    end
    subgraph R4["💰 R4 · Live Trading"]
        P08["Phase 08<br/>Live Trading"]:::planned
    end

    R0 --> R1 --> R2 --> R3 --> R4

    class R0,R1,R2,R3,R4 release
```

🟢 done · 🟠 in progress (current) · ⬜ planned

## The per-phase development loop

Every phase — and every change within a phase — follows the same loop
(see [`CONTRIBUTING.md`](CONTRIBUTING.md)):

```mermaid
flowchart TD
    classDef doc fill:#8b5cf6,stroke:#5b21b6,stroke-width:2px,color:#ffffff
    classDef step fill:#3b82f6,stroke:#1e40af,stroke-width:2px,color:#ffffff
    classDef gate fill:#ef4444,stroke:#991b1b,stroke-width:2px,color:#ffffff

    A["📖 Read the phase README<br/>docs/PHASE-XX-*.md"]:::doc --> B["🛠️ Implement the phase's scope"]:::step
    B --> C{"Significant technical<br/>decision?"}:::gate
    C -- yes --> D["📝 Write an ADR in docs/adr/<br/>before implementing"]:::doc --> B
    C -- no --> E["✅ make lint && make typecheck && make test"]:::step
    E --> F{"All green?"}:::gate
    F -- no --> B
    F -- yes --> G["📋 Fill in the phase's Outcome log"]:::doc
    G --> H["🔀 Small, reviewed PR<br/>(one logical change)"]:::step
    H --> I["🌿 Merge to main<br/>(CI must stay green)"]:::step
    I --> J["🚀 Next phase unlocked"]:::doc
```

## What the system looks like once it's running

StockSense is event-driven end to end: everything the system "knows" becomes an event on the bus,
and services react independently at one of three speeds — **Instant** (code, every tick),
**Fast** (small LLM call, event-triggered), and **Deep** (full multi-agent workflow, on demand).
Full detail in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

```mermaid
flowchart LR
    classDef instant fill:#22c55e,stroke:#166534,stroke-width:2px,color:#ffffff
    classDef fast fill:#f59e0b,stroke:#92400e,stroke-width:2px,color:#1c1917
    classDef deep fill:#8b5cf6,stroke:#5b21b6,stroke-width:2px,color:#ffffff
    classDef store fill:#0ea5e9,stroke:#075985,stroke-width:2px,color:#ffffff
    classDef client fill:#111827,stroke:#374151,stroke-width:2px,color:#ffffff

    WEB["🖥️ Web app"]:::client
    GW["API gateway (Fast)"]:::fast
    PUSH["Push gateway (Instant)"]:::instant
    BUS[("🔀 Redpanda<br/>event bus")]:::store
    TICK["Tick ingestor (Instant)"]:::instant
    STREAM["Stream engine (Instant)"]:::instant
    AGENTS["Scouts · Analysts · Skeptic<br/>LLM agents (Fast / Deep)"]:::deep
    BELIEF["Belief engine (Instant)<br/>deterministic, no LLM numbers"]:::instant
    STORE[("Redis · TimescaleDB<br/>Postgres ledger · MinIO")]:::store

    WEB <-->|REST snapshot| GW
    WEB <-->|WebSocket / SSE| PUSH
    TICK --> BUS
    BUS --> STREAM --> BUS
    BUS --> AGENTS --> BUS
    BUS --> BELIEF --> BUS
    BELIEF --> STORE
    STORE --> PUSH
```

Legend: 🟩 Instant (code, ≤1s) · 🟧 Fast (small LLM, ≤10s) · 🟪 Deep (multi-agent workflow) · 🟦 Storage/bus

## Engineering principles

- **Code computes, LLMs interpret** — no LLM output is ever used as a number in a calculation.
- **Never read the system clock directly** — always go through the injected `Clock`.
- **Every event consumer is idempotent** — processing the same event twice is harmless.
- **Every stored fact is bitemporal** — `valid_time` and `known_time`, no look-ahead bias.
- **Every workflow run pins a data snapshot** — every agent in a run sees the same data.
- **Small, reviewed changes** — one logical change per commit/PR.

## Tech stack

What each piece of technology is actually for, and whether it's implemented today, only
configured (defined in Docker Compose but never started), or still ahead:

| Layer | Tech | Status | Used for |
|---|---|---|---|
| Language | ![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white) | ✅ In use | All services and packages, Python 3.11+ |
| Validation & config | ![Pydantic](https://img.shields.io/badge/Pydantic-E92063?style=flat-square&logo=pydantic&logoColor=white) | ✅ In use | Event schemas, typed settings (`packages/schemas`, `packages/config`) |
| API layer | ![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white) ![Uvicorn](https://img.shields.io/badge/Uvicorn-2A308B?style=flat-square&logo=uvicorn&logoColor=white) | ✅ In use | `sample`, `stream_engine`, `tick_ingest`, `push`, `gateway` services (health/readyz/metrics + the gateway's `/v1` REST API) |
| Market data (free default) | ![Angel One](https://img.shields.io/badge/Angel%20One%20SmartAPI-F26522?style=flat-square) (`smartapi-python` SDK) | 🛠️ Written, unverified | Free live ticks, instrument master and historical candles via the provider-neutral `packages/market_data` (ADR-0012); TOTP login, no daily browser step — **no Angel One account was available to test it live** |
| Market data (paid option) | ![Kite Connect](https://img.shields.io/badge/Kite%20Connect-FF6B35?style=flat-square) (`kiteconnect` SDK) | 🛠️ Written, unverified | Same seam, selected with `MARKET_DATA_PROVIDER=kite`; needs the ₹500/month plan for market data |
| Event bus | ![Redpanda](https://img.shields.io/badge/Redpanda-EB1924?style=flat-square&logo=redpanda&logoColor=white) via ![Kafka protocol](https://img.shields.io/badge/Kafka%20protocol-231F20?style=flat-square&logo=apachekafka&logoColor=white) (`aiokafka` client) | 🛠️ Defined, not started | Durable event log every service publishes/subscribes to — **Redpanda is the actual server; "Kafka" here means the wire protocol it speaks** |
| Relational + time-series | ![PostgreSQL](https://img.shields.io/badge/TimescaleDB%20%2F%20PostgreSQL-4169E1?style=flat-square&logo=postgresql&logoColor=white) | 🛠️ Defined, not started | Event ledger, bars, projections (`asyncpg` client already written) |
| Cache / pub-sub | ![Redis](https://img.shields.io/badge/Redis-DC382D?style=flat-square&logo=redis&logoColor=white) | 🛠️ Defined, not started | Idempotency keys, hot state, pub/sub fan-out |
| Object store | ![MinIO](https://img.shields.io/badge/MinIO-C72E49?style=flat-square&logo=minio&logoColor=white) | 🛠️ Defined, not started | Raw payloads, replay datasets (S3 API via `boto3`) |
| Durable workflows | ![Temporal](https://img.shields.io/badge/Temporal-000000?style=flat-square&logo=temporal&logoColor=white) | 🔜 Phase 05+ | Deep-analysis, chat-turn, and trade-proposal workflows |
| Tracing & metrics | ![OpenTelemetry](https://img.shields.io/badge/OpenTelemetry-425CC7?style=flat-square&logo=opentelemetry&logoColor=white) ![Prometheus](https://img.shields.io/badge/Prometheus-E6522C?style=flat-square&logo=prometheus&logoColor=white) | ✅ Instrumented in code / 🛠️ collector not started | Distributed tracing tick→screen, RED metrics |
| Dashboards | ![Grafana](https://img.shields.io/badge/Grafana-F46800?style=flat-square&logo=grafana&logoColor=white) | 🛠️ Defined, not started | Platform health dashboard |
| Containers | ![Docker](https://img.shields.io/badge/Docker%20Compose-2496ED?style=flat-square&logo=docker&logoColor=white) | 🛠️ Defined, not started | Local infra, brought up with `make up` |
| Lint & format | ![Ruff](https://img.shields.io/badge/Ruff-D7FF64?style=flat-square&logo=ruff&logoColor=black) | ✅ In use | `make lint` |
| Type checking | ![mypy](https://img.shields.io/badge/mypy%20(strict)-2A6DB2?style=flat-square&logo=python&logoColor=white) | ✅ In use | `make typecheck` |
| Testing | ![pytest](https://img.shields.io/badge/pytest-0A9EDC?style=flat-square&logo=pytest&logoColor=white) | ✅ In use | `make test` — 301 tests passing today |

Not yet in the codebase at all: an LLM provider/gateway (`packages/llm_client` is still empty,
ADR-0006 undecided) and Dagster/MLflow (learning pipeline). The Angel One and Kite integrations exist
in code (see above) but have never run against a real account.

## Repository layout

| Path | Purpose |
|---|---|
| `docs/` | PRD, architecture, TRD, phase guides, ADRs, research notes |
| `packages/` | Shared libraries (`schemas`, `domain`, `clock`, `events`, `data_access`, `llm_client`, `config`, `observability`) |
| `services/` | Runtime services, added per phase |
| `workflows/` | Durable workflow definitions (Temporal) |
| `pipelines/` | Batch/training/backfill pipelines (Dagster) |
| `replay/` | Deterministic replay/backtest harness |
| `web/` | Browser client |
| `infra/` | Docker Compose, migrations, Grafana dashboards, scripts |
| `tests/` | Unit, integration, replay, property, fault, and load tests |

## Development

```bash
make setup       # install the workspace
make lint        # ruff check + format check
make typecheck   # mypy strict
make test        # pytest
make up / down   # local infra via docker compose (Redpanda, Postgres, Redis, MinIO, Temporal, Grafana...)
make reset       # tear down and recreate local infra volumes
make migrate     # apply database migrations
make topics      # create/sync Kafka-protocol topics on Redpanda from infra/topics.yaml
```

## Disclaimer

StockSense is a personal research and learning project. Its outputs are not investment advice.
