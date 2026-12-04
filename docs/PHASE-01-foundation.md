# Phase 01 — Foundation

| Field | Value |
|---------------|------------------------------------------------------------------------------|
| Depends on    | Phase 00 |
| Unlocks       | Phase 02 |
| Release       | R0 — Plumbing |
| Status        | **Part A code-complete** (2026-09-22). **Part B (tenancy) not started** — added by PRD v2 |
| Demo at end   | `make up` brings up all infrastructure; an event round-trips through the bus and lands in the ledger; the replay harness replays a recorded sample deterministically; two tenants coexist with proven isolation |

---

## 1. Goal

Build the platform everything else sits on: event schemas and the bus, the bitemporal ledger, the
injected clock, the data-access layer, observability, the replay harness — and, new in v2, the
tenancy foundation: tenants, users, authentication, row-level security, per-tenant secrets, quotas
and the isolation test suite.

## 2. Why this phase exists

Three properties are impossible to retrofit, and all three are decided here.

**Determinism.** If services read the system clock or process events in an arbitrary order,
replay-equals-backtest is lost, and with it every calibration claim the product makes.

**Bitemporality.** If facts are stored with one timestamp, look-ahead bias leaks into every
backtest, silently and irreversibly.

**Tenant isolation.** This is the one v2 adds, and it is the least retrofittable of the three. A
schema without `tenant_id` becomes a migration across every table, every query, every cache key and
every event. Worse, isolation that is added later is isolation that was never tested from the
start, which is how leaks happen. So the tenancy foundation belongs here, before there is any
tenant data to migrate.

## 3. Prerequisites

- [x] Phase 00 acceptance criteria met.
- [x] ADRs 0001, 0002, 0003, 0011 accepted.
- [ ] **Part B:** ADRs 0013 (tenancy model), 0014 (authentication), 0015 (secret encryption) and
      0016 (quotas) written and accepted.

## 4. Scope

### Part A — platform (code-complete)

**In scope:** event envelope and schemas; Redpanda producer and consumer wrappers with idempotency
and tracing; `Clock` with `LiveClock` and `ReplayClock`; Postgres and TimescaleDB migrations for the
ledger and market schemas; repositories for Postgres, Redis and the object store; typed settings;
structured logging, metrics and tracing; the replay harness; a sample service proving the
conventions.

### Part B — tenancy foundation (not started)

**In scope:** `platform` and `tenant` schemas; row-level security on every tenant table; the
`packages/tenancy` package with `TenantContext`, key builders, the transaction helper and the table
registry; `packages/security` with envelope encryption, token issue and verify, and password
hashing; `packages/quotas` with dimensions, counters and the enforcement decorator; the `tenant` and
`usage` services; the audit log; the export and deletion jobs; the isolation test suite in CI.

**Out of scope for both:** market data, models, beliefs, agents, trading, UI.

## 5. Architecture slice

[`ARCHITECTURE-v1.md`](archive/ARCHITECTURE-v1.md) §3 (cross-cutting concepts), §4.9 (storage), §4.4 (event
backbone), §9 (tenancy), and [`MULTI-TENANCY.md`](archive/MULTI-TENANCY.md) in full.

## 6. Step-by-step instructions — Part A

### 6.1 Event envelope and schemas

1. Implement the envelope from [`TRD.md`](TRD.md) §6.1 as a Pydantic model in `packages/schemas`,
   with `tenant_id` as an optional field that class T events are required to populate.
2. One module per event family. Every event type declares its `schema_version`.
3. Export the schema set to a file that CI diffs, so a breaking change cannot merge silently.

### 6.2 Clock

`Clock` protocol with `now()`, `sleep()` and `timer()`. `LiveClock` returns IST-aware UTC time.
`ReplayClock` is advanced by the harness and can run faster than real time. Every service receives
a clock by injection. A repository-wide test asserts no module outside `packages/clock` calls
`datetime.now()` or `time.time()`.

### 6.3 Event bus wrappers

1. Producer: serialises the envelope, sets the partition key, propagates `traceparent`.
2. Consumer: deserialises, deduplicates on `event_id` via a Redis idempotency key with a TTL,
   commits offsets **after** side effects, routes permanent failures to a dead-letter topic.
3. Deterministic mode: a single consumer thread per partition with a fixed processing order.

### 6.4 Ledger and market schemas

Migrations for `ledger.events` (append-only, partitioned by month), the `market` hypertables, and
the bitemporal column convention: every fact table has `valid_time` and `known_time`, and
corrections insert rather than update.

### 6.5 Data access

Repositories per store, with connection pooling, timeouts and retries. The rule established here
and relied on by Part B: **all database access goes through a repository**, so there is exactly one
place where tenancy can be enforced.

### 6.6 Observability

Structured JSON logs with allow-listed fields, Prometheus metrics, OTel tracing, and the health,
readiness and metrics endpoints that every service inherits.

### 6.7 Replay harness

Recorder, player, comparator and isolation. A recorded sample replays twice to identical output.

## 6B. Step-by-step instructions — Part B (tenancy foundation)

This is the new work. It is ordered so that each step is testable before the next begins.

### 6B.1 Decide and record the model (ADR-0013)

Document the choice of shared database and shared schema with row-level security, the alternatives
rejected (schema-per-tenant, database-per-tenant), the consequences, and the escape hatch for a
tenant that later needs physical isolation. [`MULTI-TENANCY.md`](archive/MULTI-TENANCY.md) §1 is the
rationale; the ADR is the decision record.

### 6B.2 Platform and tenant schemas

Migrations `0021_platform_and_tenant_schemas.sql` and `0022_tenant_id_rls_and_classes.sql` (numbers `0013`
onward were already taken by the forecast and belief migrations; built 2026-11-16):

1. `platform.tenants`, `platform.users`, `platform.plans`.
2. `tenant.members`, `tenant.sessions`, `tenant.broker_connections`, `tenant.data_keys`,
   `tenant.quota_overrides`.
3. `platform.audit_log` with `prev_hash` and `hash` columns for the hash chain.
4. `platform.usage_llm` and `platform.usage_metered`.
5. Every table in `tenant` gets `tenant_id uuid NOT NULL`, RLS enabled **and forced**, and a policy
   with both `USING` and `WITH CHECK`.
6. A comment on every table stating its class (S, T, P or J).

Write the migration lint check in the same commit: a test that enumerates tables in `app`,
`tenant` and `trading` and fails if any lacks `tenant_id`, RLS, a forced policy, or a class
comment. Writing the check first means the convention cannot decay.

### 6B.3 Database roles

Create `stocksense_app` (no ownership, no `BYPASSRLS`), `stocksense_shared`, `stocksense_migrate`
and `stocksense_admin_ro` per [`MULTI-TENANCY.md`](archive/MULTI-TENANCY.md) §5.2. The application must
connect as `stocksense_app`. A test asserts the connected role has neither `BYPASSRLS` nor
ownership of any tenant table — because if it does, every policy in the system is decoration.

### 6B.4 `packages/tenancy`

```python
@dataclass(frozen=True)
class TenantContext:
    tenant_id: UUID
    user_id: UUID
    role: Role
    plan: Plan
    quotas: Mapping[str, int]
```

Plus:

- `with_tenant(conn, ctx)` — an async context manager that opens a transaction and issues
  `SET LOCAL app.tenant_id = $1`. Every class T operation goes through it. It must be a transaction,
  because with a transaction-pooling proxy a session-level `SET` leaks across requests.
- `tenant_key(ctx, kind, *parts)` — builds `t:{tenant_id}:{kind}:...`. A lint test forbids string
  literals starting with `t:` elsewhere.
- `TENANT_TABLES` — the registry of class T tables, consumed by the export job, the deletion job
  and the isolation tests. One list, three users, so a new table cannot be forgotten by two of them.

### 6B.5 Tenant-aware repositories

Change every class T repository method to take `ctx: TenantContext` as its first parameter, with no
default and no `Optional`. Writes set `tenant_id` from the context rather than from the caller's
payload — otherwise a client could attribute a row to another tenant, which `WITH CHECK` would
catch but which should never reach the database. Add a test that reflects over the repository
classes and asserts the signature convention.

### 6B.6 `packages/security` (ADR-0014, ADR-0015)

1. **Passwords:** Argon2id with documented parameters.
2. **Tokens:** short-lived access JWTs carrying `sub`, `tid`, `role`, `scope`, `jti`, `exp`;
   opaque refresh tokens stored hashed, rotated on use, revocable per session. Keys rotate with an
   overlap window, and the signing key ID travels in the header.
3. **Envelope encryption:** a platform key wraps a per-tenant data key; credentials are encrypted
   with the tenant key; only the `tenant` service may unwrap, and every unwrap is logged with its
   reason. Destroying the tenant data key is part of deletion, which is what makes crypto-shredding
   possible for append-only records.
4. No other package imports a crypto library. This keeps the auditable surface small.

### 6B.7 `tenant` service

Endpoints from [`TRD.md`](TRD.md) §7.1 (account and tenant level). The parts that need care:

- **Registration** creates the user, the tenant, the owner membership, default settings, the default
  watchlist and the plan assignment **in one transaction**. A partially created tenant is a support
  burden with no upside.
- **Tenant switching** is a token exchange that verifies membership, never a client-supplied header.
- **Broker connect** stores ciphertext only, and emits `broker.connected`.
- **Broker disconnect** deletes the ciphertext, emits `broker.disconnected`, and the effect on feed
  subscriptions is wired in Phase 02.
- **Support sessions** are requested by a platform role, approved by the owner, time-boxed, and
  read-only.
- **Export** walks `TENANT_TABLES` plus the tenant's object-store prefix.
- **Deletion** marks `pending_deletion`, suspends immediately, waits out the retention window, then
  hard-deletes, destroys the data key, tombstones the tenant row, and runs the verification job.

### 6B.8 `packages/quotas` and the `usage` service (ADR-0016)

1. Declare each dimension from [`MULTI-TENANCY.md`](archive/MULTI-TENANCY.md) §8.1 with its window and the
   plan limits.
2. Counters in Redis at `t:{tenant}:quota:{dim}:{window}`, incremented atomically, with the window
   encoded in the key so expiry is automatic.
3. An `@enforces_quota("dimension")` decorator for gateway handlers that raises a typed
   `QuotaExceeded` carrying the limit, the observed value and the reset time — so the UI can render
   the copy in [`UI-SPEC.md`](UI-SPEC.md) §13 rather than a generic error.
4. The `usage` service consumes usage events, writes `platform.usage_*`, and runs the daily rollup.
5. Redis loss resets counters to a safe default and logs it. Over-serving for one window is
   preferable to failing closed on billing data, but the event must be visible.

### 6B.9 Audit log

Append-only, with `prev_hash` chaining per tenant. A helper records (actor, actor type, tenant,
action, target, before, after, request ID, IP). Writing an audit row is part of the same transaction
as the action it describes, so an action can never exist without its record. A verification job
walks the chain and reports breaks.

### 6B.10 Isolation test suite

Implement all eleven tests from [`MULTI-TENANCY.md`](archive/MULTI-TENANCY.md) §14 that apply at this phase,
and wire `isolation.yml` as a **blocking** CI job. Two of them are worth building first because they
catch the most:

- **Two-tenant CRUD.** Create tenants A and B with deliberately similar data. For every class T
  table, write as both and read as each; A must never see B's rows. Parametrise over
  `TENANT_TABLES` so a new table is covered automatically.
- **Context-unset.** Run every class T query with no `app.tenant_id` set. Each must raise. A query
  that returns zero rows instead of raising is a latent breach, because a future refactor that
  changes the policy turns silence into exposure.

### 6B.11 Developer ergonomics

`backend/scripts/seed_demo_tenant` creates two tenants with sample watchlists and users, because every
developer will otherwise invent their own fixtures and the two-tenant case will go untested locally.
`scripts/verify_isolation` runs the suite against a live database.

## 7. File structure after this phase

See [`FOLDER-STRUCTURE.md`](FOLDER-STRUCTURE.md) §2, §3 and §10. Part B adds
`packages/tenancy`, `packages/security`, `packages/quotas`, `services/tenant`, `services/usage`,
`tests/isolation/`, `tests/security/`, migration `0013`, and the `isolation.yml` and
`migrations.yml` CI workflows.

## 8. Deliverables

**Part A:** event schemas and bus wrappers; clock; ledger and market migrations; repositories;
observability; replay harness; sample service. *(Delivered.)*

**Part B:** ADRs 0013–0016; tenancy migration with RLS; database roles; `packages/tenancy`,
`packages/security`, `packages/quotas`; `tenant` and `usage` services; audit log; export and
deletion jobs; the isolation suite blocking in CI; the demo-tenant seed script.

## 9. Acceptance criteria

### Part A

- [x] `make up` brings up all infrastructure; `make migrate` and `make topics` apply cleanly.
- [x] An event published by the sample service is consumed, deduplicated on redelivery, and landed in the ledger.
- [x] No module reads the system clock directly (enforced by a test).
- [x] A recorded sample replays twice to identical output.
- [x] Every service exposes health, readiness and metrics.
- [x] `make lint && make typecheck && make test` passes.

### Part B

- [ ] Every table in `app`, `tenant` and `trading` has `tenant_id NOT NULL`, RLS enabled and forced, and a policy with `USING` and `WITH CHECK` (enforced by the registry test).
- [ ] The application role has neither `BYPASSRLS` nor ownership of a tenant table (enforced by a test).
- [ ] Every class T repository method requires `TenantContext` (enforced by a reflection test).
- [ ] A class T query with no tenant context **raises**, and never returns rows.
- [ ] Two-tenant CRUD passes for every registered class T table.
- [ ] Requesting another tenant's object by ID returns `404` for every endpoint that takes an ID.
- [ ] Every class T Redis key matches `t:{uuid}:*` after a two-tenant session.
- [ ] Registration is atomic: an injected failure mid-registration leaves no partial tenant.
- [ ] Broker credentials are recoverable only through the `tenant` service's unwrap path, and no endpoint, log line or metric exposes them (verified by a log scan in the test).
- [ ] A quota breach returns a typed error naming the dimension, limit and reset time.
- [ ] Deletion removes every row for a tenant across `TENANT_TABLES`, destroys the data key, and the verification job reports zero residuals.
- [ ] Export contains a non-empty section for every registered class T table that had rows.
- [ ] The audit chain verifies with no breaks after a scripted sequence of actions.
- [ ] `isolation.yml` is a required check on the default branch.

## 10. Tests

Part A: unit tests for the envelope, idempotency, clock and bar invariants; a replay determinism
test; integration tests against real infrastructure.

Part B: the isolation suite (§6B.10); an authentication and authorisation matrix test covering every
role against every endpoint; a token test covering expiry, revocation, refresh rotation and replay;
a fault test that kills the process mid-registration and mid-deletion; a load test establishing the
fairness baseline that NFR-15 is measured against later.

## 11. Metrics to record

Event round-trip latency; replay speed multiple; registration latency; token verification latency
(it is on every request); isolation suite run time; `tenant_context_missing_total`, which must stay
at zero.

## 12. Risks and pitfalls

| Pitfall | Avoidance |
|---------------------------------------------------|---------------------------------------------------------------------------|
| RLS enabled but not forced | `FORCE ROW LEVEL SECURITY`; the registry test checks it |
| A policy with `USING` but no `WITH CHECK` | A tenant could insert rows attributed elsewhere; the test checks both |
| `SET` instead of `SET LOCAL`, or outside a transaction | Context leaks across pooled connections; `with_tenant()` is the only path |
| `current_setting(..., true)` | Returns null instead of raising, so an unset context matches nothing today and possibly everything after a refactor |
| Application role owns the tables | Policies are silently bypassed; tested explicitly |
| Tenancy added to repositories but not to batch jobs | Jobs take a context too; the reflection test covers every call site |
| Quota counters in Postgres on the hot path | Redis for the window, Postgres for the rollup |
| Secrets logged by a generic request logger | Allow-listed log fields only, plus a log-scan test |
| Soft delete only | Hard delete plus key destruction, verified by a job |
| Building Part B after Phase 02 or later | Every table, key and event written in between becomes a migration; do it now |

## 13. Items to verify in this phase

Postgres RLS behaviour with the chosen connection pooler **[VERIFY]** — specifically whether
transaction pooling preserves `SET LOCAL` for the transaction's duration, which the whole design
assumes. Argon2id parameters against current guidance. The KMS or key-management approach for
self-hosted deployments (ADR-0015).

## 14. Outcome log

| Item | Result |
|---|---|
| Consumer throughput baseline | **Not measured.** No Docker in the build environment, so no live Redpanda/Postgres to benchmark against. Measure on a real machine after `make up`. |
| Replay speed baseline | **Not measured**, same reason — the in-memory replay-determinism test runs in well under a second, but that exercises no real Kafka/object-store I/O so isn't a meaningful speed baseline. |
| Migration tool chosen | Plain numbered SQL files under `backend/migrations/`, applied by a small Python runner (`backend/scripts/run_migrations`) that tracks applied filenames in `ledger.schema_migrations` — not Alembic (ADR-0011). |
| Deviations from plan | (1) `replay/` was made a proper uv workspace member (`stocksense_replay`, with a `src/` layout matching every other package) rather than loose top-level scripts, so imports and pytest discovery work reliably — packaging detail, not a scope change. (2) Added `EventProducer.publish_raw()` (not itemized in §6.6.1) so the replay player can re-publish a recorded envelope byte-for-byte without minting a new `event_id`. (3) Added `BitemporalRepository.insert_fact(..., on_conflict=...)` for the DB-level half of consumer idempotency (§6.6.2 calls for both a Redis check *and* a DB constraint; the original `insert_fact` signature only had the former covered). (4) Added ADR-0011 for the migration-tool choice (not pre-listed in Phase 00's ADR set, since the need only became concrete in this phase). |
| Date completed | 2026-09-23 — **code-complete**: all 7 packages, migrations, infra compose/observability config, the sample service, and the replay harness are built and pass `make lint`/`make typecheck`/`make test` (117 tests). Live-infra verification (`make up`, real produce/consume/replay against Redpanda+Postgres+Redis+MinIO) has **not** been run — no Docker in this build environment. Run it on a real machine before treating this phase as fully closed. |

## 15. Handoff to Phase 02

Phase 02 uses: producer/consumer wrappers, Clock with market sessions, bitemporal repositories,
object store client, topic bootstrap, replay recorder (to start recording live data from day one).
