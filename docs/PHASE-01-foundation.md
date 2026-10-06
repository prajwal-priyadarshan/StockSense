# Phase 01 — Foundation

| Field | Value |
|---|---|
| Depends on | Phase 00 |
| Unlocks | Phase 02 |
| Release | R0 — Plumbing |
| Demo at end | `make up` starts all infrastructure; a sample event is produced, consumed idempotently, persisted to the ledger, traced end to end; the replay harness replays a tiny recorded dataset deterministically |

---

## 1. Goal

Build the platform every service stands on: infrastructure, shared packages (schemas, events,
clock, config, observability, data access), database migrations, and the replay harness.

## 2. Why this phase exists

Principles P2–P6 and P10 (event sourcing, bitemporality, replay = backtest, idempotency,
observability) are cheap to build in now and extremely expensive to retrofit. Every later service
will simply use these packages.

## 3. Prerequisites

- [ ] Phase 00 acceptance criteria met.
- [ ] ADRs 0001, 0002, 0003 accepted.

## 4. Scope

**In scope**
- Docker Compose for: Redpanda (+ console), PostgreSQL with TimescaleDB and pgvector, Redis,
  MinIO, Temporal server (+ UI), OpenTelemetry collector, Prometheus, Grafana.
- Shared packages: `config`, `observability`, `clock`, `schemas`, `events`, `data_access`,
  `domain` (initial types).
- Database migrations for `ledger`, `market` (empty hypertables), `app`, `projection` schemas.
- Event envelope, topic creation script, DLQ convention.
- Replay harness v0.
- A `sample` service proving the full pattern.

**Out of scope**
- Broker connectivity, real market data, any model or agent.

## 5. Architecture slice

Event backbone (ARCHITECTURE §4.4), storage (§4.8), clock (§3.4), snapshots (§3.5, skeleton),
envelope (§3.6), observability (§11).

## 6. Step-by-step instructions

### 6.1 Infrastructure (Compose)
1. Create `infra/compose/docker-compose.infra.yml` with the services listed in scope, named
   volumes, health checks, and a shared network.
2. Create profiles: `infra` (default), `observability`, `workflows` (Temporal), so you can start
   only what you need.
3. `make up` / `make down` / `make reset` (destroys volumes after confirmation).
4. Verify each UI loads: Redpanda console, Temporal UI, Grafana, MinIO console.

### 6.2 `packages/config`
1. Typed settings class loaded from environment + `.env`; environment enum
   (`local`, `replay`, `paper`, `live`).
2. Secrets marked as secret types (never logged).
3. Runtime-tunable parameters stored in `ledger.config_versions` with `config.changed` events
   (loader reads the version active "as of" the Clock time).

### 6.3 `packages/observability`
1. Structured JSON logging with standard fields: `service`, `env`, `correlation_id`, `symbol`,
   `snapshot_id`, `trace_id`.
2. OpenTelemetry tracer/meter setup; exporter to the collector.
3. Prometheus metrics helper; standard HTTP `/metrics`.
4. Health/readiness helpers.

### 6.4 `packages/clock`
1. `Clock` interface: `now()`, `sleep_until()`, `schedule()`, `market_session(now)`.
2. `LiveClock`: UTC internally, IST conversion helpers, NSE session calendar (from Phase 00
   research; holiday calendar loaded from a data file).
3. `ReplayClock`: time advanced by the replay harness; `sleep_until` returns when harness advances.
4. Lint rule or test that forbids direct `datetime.now()` / `time.time()` in services
   (e.g. a custom check in CI that greps for them outside `packages/clock`).

### 6.5 `packages/schemas`
1. `EventEnvelope` model (TRD §6.1) with UUIDv7 `event_id`.
2. Initial payload models: `config.changed`, `sample.created` (test only).
3. Schema export script → `packages/schemas/exported/*.json`; CI job that fails on breaking changes
   relative to the committed export unless `schema_version` is incremented.

### 6.6 `packages/events`
1. Producer wrapper: builds envelope, injects `traceparent`, sets partition key, `known_time` from
   Clock, synchronous delivery confirmation option.
2. Consumer wrapper:
   - Deserialises and validates envelope + payload.
   - Idempotency: checks/sets `idem:{group}:{event_id}` in Redis (TTL) **and** relies on
     database unique constraints for durable effects.
   - Commits offsets **after** side effects succeed.
   - Retry with backoff; after N failures publishes to `{topic}.dlq` with error info.
   - Extracts trace context and starts a span.
3. Topic bootstrap script `infra/scripts/create_topics` reading `infra/topics.yaml`
   (name, partitions, retention).

### 6.7 `packages/data_access`
1. Postgres connection pool (async), transaction helper.
2. Repository base with bitemporal helpers: `as_of(known_time)` filter builder, insert-only facts.
3. Redis client wrapper (pub/sub, hashes, sorted sets, locks).
4. Object store client wrapper (put/get by content hash; returns `raw_ref`).

### 6.8 Migrations
1. Choose a migration tool (e.g. Alembic or plain SQL with a runner) — record in ADR.
2. Create schemas: `ledger`, `market`, `projection`, `app`, `trading`, `docs`.
3. Tables now: `ledger.events` (append-only, monthly partitions), `ledger.config_versions`,
   `ledger.snapshots`, `app.users`, `app.settings`. Empty hypertables `market.bars_1m`,
   `market.bars_1d` created (populated in Phase 02).
4. Enable extensions: timescaledb, vector (verify availability in your image).

### 6.9 `packages/domain` (initial)
Define core value types used everywhere: `Symbol`, `Horizon`, `Scenario`, `Money`, `Pct`,
`EventId`, `SnapshotId`; enums for market session states.

### 6.10 Replay harness v0 (`replay/`)
1. Dataset manifest format (YAML): period, topics, source files (JSONL/Parquet), raw object refs.
2. Recorder: a consumer that dumps selected topics to JSONL/Parquet in the object store.
3. Player: reads a manifest, advances `ReplayClock`, publishes events in `(known_time, event_id)`
   order into an isolated topic namespace (e.g. prefix `replay.{run_id}.`) or isolated cluster.
4. Isolation: each replay writes to its own database schema or database (`replay_{run_id}`).
5. Comparator: diffs ledger outputs of two runs; exits non-zero on differences.

### 6.11 Sample service (`services/sample`)
A throwaway service that consumes `sample.created`, writes a row to `ledger.events`, and emits
`sample.processed`. Use it to prove: envelope, idempotency (send duplicates), DLQ (send a poison
message), tracing (see the trace in Grafana/Tempo or the collector logs), metrics, health, replay
determinism.

### 6.12 Grafana
Provision a "Platform" dashboard: consumer lag, events/sec per topic, DLQ counts, service health.

## 7. File structure after this phase

```
stocksense/
├── infra/
│   ├── compose/
│   │   ├── docker-compose.infra.yml
│   │   └── docker-compose.services.yml
│   ├── topics.yaml
│   ├── scripts/
│   │   ├── create_topics
│   │   ├── wait_for_infra
│   │   └── reset_dev
│   ├── migrations/
│   │   ├── 0001_schemas_and_extensions.sql
│   │   ├── 0002_ledger_events.sql
│   │   ├── 0003_config_and_snapshots.sql
│   │   ├── 0004_app_users_settings.sql
│   │   └── 0005_market_hypertables.sql
│   ├── otel/collector.yaml
│   ├── prometheus/prometheus.yml
│   └── grafana/
│       ├── provisioning/
│       └── dashboards/platform.json
├── packages/
│   ├── config/src/stocksense_config/        settings.py, runtime_config.py
│   ├── observability/src/stocksense_obs/    logging.py, tracing.py, metrics.py, health.py
│   ├── clock/src/stocksense_clock/          base.py, live.py, replay.py, calendar.py, data/holidays.*
│   ├── schemas/src/stocksense_schemas/      envelope.py, config_events.py, sample_events.py, export.py
│   │   └── exported/                        *.json
│   ├── events/src/stocksense_events/        producer.py, consumer.py, idempotency.py, dlq.py, tracing.py
│   ├── data_access/src/stocksense_data/     postgres.py, bitemporal.py, redis.py, objectstore.py
│   └── domain/src/stocksense_domain/        types.py, enums.py
├── services/
│   └── sample/                              main.py, handlers.py, Dockerfile, pyproject.toml
├── replay/
│   ├── manifests/sample.yaml
│   ├── recorder.py
│   ├── player.py
│   ├── isolation.py
│   └── comparator.py
└── tests/
    ├── unit/        clock, envelope, bitemporal filters, config loader
    ├── property/    envelope round-trip, UUIDv7 ordering
    ├── integration/ producer→consumer→ledger, idempotency, DLQ
    └── replay/      sample dataset determinism
```

(File names are suggestions; keep the package boundaries.)

## 8. Deliverables

1. Running infrastructure with health checks.
2. Seven shared packages with tests.
3. Migrations for the base schemas.
4. Replay harness v0 with recorder, player, comparator.
5. Sample service demonstrating every platform guarantee.
6. Platform Grafana dashboard.

## 9. Acceptance criteria

Code-complete and verified by unit/component tests (no Docker available in the build
environment — see §14 for what still needs a real machine):

- [ ] `make up` brings all infra to healthy state from a clean machine — **not run**; compose
      file, profiles and `wait_for_infra` are written but never executed against real Docker.
- [x] Sending the same `sample.created` event 3 times produces exactly one ledger row — verified
      at the unit level: `IdempotencyGuard` (Redis TTL check) plus `insert_fact(...,
      on_conflict="ON CONFLICT (event_id, known_time) DO NOTHING")` (durable DB-level guarantee).
      Not exercised against a live Postgres/Redis/Redpanda.
- [x] A poison message ends up in `sample.created.dlq` after N retries with error details —
      verified in `packages/events/tests/test_consumer.py` against a fake Kafka consumer/producer.
- [ ] One trace spans producer → consumer → database write — trace-context injection/extraction
      through the envelope's `trace` field is implemented and unit-tested; not verified end to end
      against a live OTel collector.
- [x] `/healthz`, `/readyz`, `/metrics` exist on the sample service — verified with FastAPI's
      `TestClient` against a fake `AppState` (`services/sample/tests/test_main.py`).
- [x] No service code calls the system clock directly (CI check passes) —
      `tests/unit/test_no_direct_clock_calls.py`.
- [x] Replaying the sample dataset twice produces identical ledger outputs (comparator passes) —
      verified with an in-memory fixture standing in for a recorded dataset
      (`tests/replay/test_sample_replay_determinism.py`); not exercised against real
      Redpanda/MinIO/Postgres.
- [x] Schema export committed; CI fails on an intentional breaking change without version bump —
      `packages/schemas/exported/*.json` committed; `packages/schemas/tests/test_export.py` plus
      a dedicated `python -m stocksense_schemas.export --check` CI step.

## 10. Tests

- Unit: Clock implementations, session calendar edge cases (pre-open, holidays), envelope
  validation, bitemporal query builder.
- Property: envelope serialise/deserialise round-trip; UUIDv7 monotonic within a millisecond.
- Integration (containers): produce/consume, idempotency, DLQ, offset commit after failure.
- Replay: determinism of sample dataset.

## 11. Metrics to record

Baseline consumer throughput (events/sec) for the sample service on your machine; replay speed for
the sample dataset. Record in the outcome log — they are reference points for later phases.

## 12. Risks and pitfalls

| Pitfall | Avoidance |
|---|---|
| Committing offsets before DB write | Consumer wrapper commits only after handler returns successfully |
| Hidden wall-clock usage (libraries, defaults) | Pass Clock explicitly; CI grep check; review timestamps in tests |
| Replay leaking into live data | Separate topic prefix and database per replay run |
| Over-generic abstractions | Build only what the sample service needs; extend in later phases |

## 13. Items to verify in this phase

- TimescaleDB and pgvector available together in your chosen Postgres image.
- Temporal server image and Python SDK versions compatible (V9, initial).

## 14. Outcome log

| Item | Result |
|---|---|
| Consumer throughput baseline | **Not measured.** No Docker in the build environment, so no live Redpanda/Postgres to benchmark against. Measure on a real machine after `make up`. |
| Replay speed baseline | **Not measured**, same reason — the in-memory replay-determinism test runs in well under a second, but that exercises no real Kafka/object-store I/O so isn't a meaningful speed baseline. |
| Migration tool chosen | Plain numbered SQL files under `infra/migrations/`, applied by a small Python runner (`infra/scripts/run_migrations`) that tracks applied filenames in `ledger.schema_migrations` — not Alembic (ADR-0011). |
| Deviations from plan | (1) `replay/` was made a proper uv workspace member (`stocksense_replay`, with a `src/` layout matching every other package) rather than loose top-level scripts, so imports and pytest discovery work reliably — packaging detail, not a scope change. (2) Added `EventProducer.publish_raw()` (not itemized in §6.6.1) so the replay player can re-publish a recorded envelope byte-for-byte without minting a new `event_id`. (3) Added `BitemporalRepository.insert_fact(..., on_conflict=...)` for the DB-level half of consumer idempotency (§6.6.2 calls for both a Redis check *and* a DB constraint; the original `insert_fact` signature only had the former covered). (4) Added ADR-0011 for the migration-tool choice (not pre-listed in Phase 00's ADR set, since the need only became concrete in this phase). |
| Date completed | 2026-09-23 — **code-complete**: all 7 packages, migrations, infra compose/observability config, the sample service, and the replay harness are built and pass `make lint`/`make typecheck`/`make test` (117 tests). Live-infra verification (`make up`, real produce/consume/replay against Redpanda+Postgres+Redis+MinIO) has **not** been run — no Docker in this build environment. Run it on a real machine before treating this phase as fully closed. |

## 15. Handoff to Phase 02

Phase 02 uses: producer/consumer wrappers, Clock with market sessions, bitemporal repositories,
object store client, topic bootstrap, replay recorder (to start recording live data from day one).
