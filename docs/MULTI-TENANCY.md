# StockSense — Multi-Tenancy Design

| Field | Value |
|--------------|-----------------------------------------------------------------------|
| Document     | Multi-tenancy design |
| Version      | v1 (introduced with PRD v2) |
| Status       | Draft |
| Last updated | 2026-10-06 |
| Related      | [`PRD.md`](PRD.md) §7, [`ARCHITECTURE.md`](ARCHITECTURE.md), [`TRD.md`](TRD.md) |

This document is the single source of truth for how tenant isolation works. Every phase guide
refers back to it rather than restating the rules. If an implementation detail here conflicts with
`TRD.md`, raise an ADR and fix both.

---

## Contents

1. [The one-sentence model](#1-the-one-sentence-model)
2. [Why a shared analytical core](#2-why-a-shared-analytical-core)
3. [Data classification](#3-data-classification)
4. [Identity, authentication and tenant resolution](#4-identity-authentication-and-tenant-resolution)
5. [Database isolation](#5-database-isolation)
6. [Cache and bus isolation](#6-cache-and-bus-isolation)
7. [Per-tenant secrets](#7-per-tenant-secrets)
8. [Quotas and noisy-neighbour isolation](#8-quotas-and-noisy-neighbour-isolation)
9. [Cost attribution](#9-cost-attribution)
10. [LLM isolation](#10-llm-isolation)
11. [Trading isolation](#11-trading-isolation)
12. [Audit, support and impersonation](#12-audit-support-and-impersonation)
13. [Lifecycle: create, suspend, export, delete](#13-lifecycle-create-suspend-export-delete)
14. [Testing isolation](#14-testing-isolation)
15. [Anti-patterns](#15-anti-patterns)

---

## 1. The one-sentence model

**One Postgres cluster, one logical database, shared schemas for market and analytical data,
tenant-scoped rows protected by row-level security for everything personal, and a tenant context
that is resolved once at the edge and carried through every event, query, cache key and LLM call.**

This is the "shared database, shared schema, row-level security" pattern. It is chosen over
schema-per-tenant and database-per-tenant because:

- The analytical core is identical for all tenants, so duplicating it per tenant would multiply
  compute and storage for no benefit.
- Migrations across hundreds of schemas are operationally painful.
- Connection-pool pressure grows with the number of databases.

The cost of this choice is that **isolation is enforced by code and by database policy rather than
by physical separation**, so it must be tested as a first-class feature (§14). If a future tenant
requires physical separation (an institutional customer, say), the escape hatch is to run a
separate deployment for that tenant — the architecture permits it, the data model does not need to
change, and that decision needs its own ADR.

## 2. Why a shared analytical core

A belief about `INFY` is a function of market data and public information. It does not depend on
who is asking. Therefore:

- Bars, features, instruments and corporate actions are computed **once**.
- Evidence, beliefs, forecasts, calibration and reliability weights are computed **once**.
- Deep analysis of a symbol, keyed by snapshot, is cached **once** and may be served to any tenant.

What is per tenant is the *selection* and the *action*: which symbols I watch, what I asked, what I
was alerted to, what I hold, what I approved.

Two consequences worth stating plainly:

1. **Unit economics.** Adding a tenant adds the cost of their queries, their chat turns and their
   push connections — not the cost of a second analytical pipeline. This is the main reason the
   product is viable for many users.
2. **Honesty is uniform.** Every tenant sees the same calibration record for the same model. There
   is no per-tenant tuning that could flatter one user's holdings.

## 3. Data classification

Every table, topic, cache key and object-store prefix must be classified. The classification
decides whether `tenant_id` is required.

| Class | Meaning | `tenant_id`? | Examples |
|---|---|---|---|
| **S — Shared** | Derived from public information; identical for all tenants | No | `market.bars_1m`, `market.features_1d`, `market.instruments`, `ledger.evidence`, `ledger.belief_versions`, `ledger.forecasts`, `ledger.reliability_weights`, `ledger.lr_tables`, `docs.documents`, calibration reports, screener lists |
| **T — Tenant-owned** | Belongs to one tenant; invisible to all others | **Yes, mandatory** | `app.watchlists`, `app.alert_rules`, `app.notifications`, `app.conversations`, `app.messages`, `app.settings`, `app.quota_usage`, `trading.*`, `tenant.broker_connections`, `tenant.members` |
| **P — Platform** | Operational data about the platform itself | No, but may reference a tenant | `platform.tenants`, `platform.audit_log`, `platform.plans`, `platform.incidents` |
| **J — Joined** | A tenant-owned row that points at shared data | Yes | `app.watchlist_items(tenant_id, symbol)` — the symbol is shared, the membership is private |

Rules:

- A new table **cannot be merged** without a classification recorded in its migration comment. CI
  enforces this: a migration that creates a table in the `app` or `trading` schema without a
  `tenant_id` column and an RLS policy fails the build.
- Class S tables must **never** gain a `tenant_id`. If a feature seems to need per-tenant beliefs,
  that is a signal the feature is actually a per-tenant *view* over shared beliefs.
- Class T tables must **never** be read without a tenant context, including in batch jobs.

## 4. Identity, authentication and tenant resolution

### 4.1 Objects

```
platform.tenants      one row per workspace
platform.users        one row per human; a user may belong to several tenants
tenant.members        (tenant_id, user_id, role) — the join, class T
```

A user's identity is global; their *authorisation* is always per tenant.

### 4.2 Tokens

Access tokens are short-lived JWTs carrying `sub` (user), `tid` (active tenant), `role`, `scope`,
`jti` and `exp`. Refresh tokens are opaque, stored hashed, revocable per session, and rotated on
use.

Hard rules:

- `tid` is **not** taken from a request header, query parameter or body. It comes from the token, or
  from an explicit, authorised tenant-switch endpoint that issues a new token.
- A token with no `tid` can call only account-level endpoints (list my tenants, create a tenant).
  It can never reach a data endpoint.
- Service-to-service calls carry a service identity plus an explicit `tenant_id` argument; there is
  no ambient "current tenant" global in service code.

### 4.3 Request lifecycle

```
request → verify token → resolve TenantContext(tenant_id, user_id, role, plan, quotas)
        → open DB connection → SET LOCAL app.tenant_id = <tenant_id>
        → handler receives TenantContext explicitly
        → every repository call requires it
        → response
```

`TenantContext` is a frozen dataclass in `packages/tenancy`. Repositories in
`packages/data_access` take it as a required first argument. There is no default and no `Optional`.
This makes "forgot to filter by tenant" a type error rather than a data breach.

### 4.4 Not-found over forbidden

An authenticated member of tenant A requesting an object owned by tenant B gets `404`. Returning
`403` would confirm the object exists. This is PRD AC0.3 and it applies to every endpoint that
takes an ID.

## 5. Database isolation

### 5.1 Row-level security

Every class T table:

```sql
-- migration comment required: class: T (tenant-owned)
ALTER TABLE app.alert_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.alert_rules FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation ON app.alert_rules
  USING (tenant_id = current_setting('app.tenant_id')::uuid)
  WITH CHECK (tenant_id = current_setting('app.tenant_id')::uuid);
```

Notes that matter:

- `FORCE ROW LEVEL SECURITY` is required so the policy also applies to the table owner.
- `USING` protects reads; `WITH CHECK` protects writes. Both are required — without `WITH CHECK` a
  tenant could insert a row attributed to another tenant.
- The application connects as a role that is **not** the table owner and does **not** have
  `BYPASSRLS`.
- `current_setting('app.tenant_id')` must be set with `SET LOCAL` inside a transaction so it cannot
  leak across pooled connections. With a transaction-pooling proxy, this is only safe inside an
  explicit transaction; the data-access layer therefore wraps every tenant-scoped operation in one.
- A missing setting must raise, not default. Use `current_setting('app.tenant_id')` without the
  `missing_ok` argument so an unset context errors instead of matching nothing (or worse,
  everything).

### 5.2 Roles

| Role | Purpose | RLS |
|---|---|---|
| `stocksense_app` | All request-path and worker access to tenant data | Subject to RLS |
| `stocksense_shared` | Writers of class S data (stream engine, belief engine, auditor) | No tenant tables granted |
| `stocksense_migrate` | Migrations only | Owner, used by nothing else |
| `stocksense_admin_ro` | Platform support read-only on class P plus aggregates | Subject to RLS; no tenant content grants |

### 5.3 Indexing

`tenant_id` leads every composite index on a class T table, because every query filters on it:
`(tenant_id, created_at DESC)`, `(tenant_id, symbol)`, and so on. A class T index that does not
start with `tenant_id` is a review finding.

### 5.4 Migrations

- Additive by default; a migration that rewrites a large tenant table needs a documented plan.
- Every migration states the class of each table it touches.
- A migration that adds a class T table and forgets RLS is caught by a test that enumerates tables
  in `app` and `trading` and asserts each has RLS enabled plus a policy.

## 6. Cache and bus isolation

### 6.1 Redis keys

Shared data keeps its existing global keys. Tenant data is namespaced:

| Key | Class |
|---|---|
| `live:{symbol}` | S |
| `belief:{symbol}:{horizon}` | S |
| `screener:{list}` | S |
| `status:feed`, `status:market` | S |
| `t:{tenant_id}:alerts` | T |
| `t:{tenant_id}:orders` | T |
| `t:{tenant_id}:quota:{dimension}` | T |
| `t:{tenant_id}:killswitch` | T |
| `killswitch:platform` | P |

Rule: **a tenant key must begin with `t:{tenant_id}:`**. A helper in `packages/tenancy` builds
these; raw string concatenation of tenant keys is forbidden and caught by a lint rule.

### 6.2 Topics

Shared events stay partitioned by symbol. Tenant events carry `tenant_id` in the envelope and are
partitioned by `tenant_id`:

| Topic | Class | Partition key |
|---|---|---|
| `market.*`, `evidence.created`, `belief.updated`, `forecast.*`, `reliability.updated` | S | symbol |
| `alert.triggered`, `order.*`, `proposal.*`, `killswitch.toggled`, `watchlist.changed`, `quota.exceeded` | T | tenant_id |
| `config.changed`, `tenant.*` | P | tenant_id or none |

A consumer of a class T topic must assert `tenant_id` is present and set the database context from
it. A consumer that processes a class T event without a tenant context fails closed.

### 6.3 Object store

```
s3://stocksense/shared/raw/{source}/{date}/...        class S
s3://stocksense/shared/replay/{dataset}/...           class S
s3://stocksense/tenants/{tenant_id}/exports/...       class T
s3://stocksense/tenants/{tenant_id}/llm-calls/...     class T
```

Per-tenant prefixes make deletion a prefix operation and make accidental cross-tenant reads
structurally visible in code review.

## 7. Per-tenant secrets

Broker credentials are the most sensitive data in the system.

- **Envelope encryption.** A platform key (in a KMS or, for self-hosting, an operator-supplied
  master key) wraps a per-tenant data key. Credentials are encrypted with the tenant data key.
- The plaintext data key exists only in process memory, for the duration of one operation.
- Ciphertext, key ID and key version are stored; rotation re-wraps without re-encrypting payloads.
- **No read path.** There is no endpoint, admin screen, log line, metric label or LLM prompt that
  returns a credential. The only consumer is the broker adapter, which receives a short-lived
  session object, not the raw secret.
- Access to the decryption path is logged with the reason (`feed_subscribe`, `place_order`,
  `portfolio_sync`), the tenant, and the caller.
- Revocation on disconnect is immediate and audited; the stored ciphertext is deleted, not just
  flagged.

## 8. Quotas and noisy-neighbour isolation

### 8.1 Enforcement points

| Dimension | Enforced at | Mechanism |
|---|---|---|
| API requests/min | Gateway | Token bucket in Redis, per tenant and per user |
| WebSocket connections | Push gateway | Connection registry per tenant, hard cap |
| Symbols watched | Gateway on write; tick ingest on subscribe | Count against plan |
| Chat turns/day | LLM gateway | Budget key `tenant:{id}:day:{date}` |
| Deep analyses/day | Conductor | Counter plus workflow admission control |
| Alert rules | Gateway | Count against plan |
| Alerts/hour | Sentinel | Token bucket, then digest mode |
| Storage | Retention jobs | Per-tenant row and byte accounting |

### 8.2 Fairness, not just caps

A cap stops abuse; it does not stop one tenant's heavy-but-legal use from delaying another's. So:

- **Separate task queues by work class** (`chat`, `analysis`, `eod`, `replay`), and within a queue,
  admission control per tenant so one tenant cannot occupy all workers.
- **Weighted round-robin** over tenants for queued deep analyses, rather than FIFO.
- **The Instant path is never per-tenant work.** Ticks, bars, features and beliefs are computed
  once, so no tenant can slow the real-time path for another. This is the strongest isolation
  property in the design and it comes free from the shared core.
- Sentinel evaluates rules grouped by triggering event, not by tenant, so the cost is proportional
  to events rather than to the number of tenants times events.

### 8.3 Degradation order

When the platform is under pressure, shed load in this order, and say so in the UI:

1. Replay and backtest jobs.
2. Scheduled deep analyses (keep user-triggered ones).
3. Fundamental and narrative LLM work.
4. Chat (with a clear "busy, try again" message).
5. Alerts (switch to digest).
6. Never: the Instant path, trading safety checks, or reconciliation.

## 9. Cost attribution

Every unit of spend must be attributable, or the business cannot be run.

- Every LLM call carries `tenant_id`, `task_class`, `prompt_version`, tokens in and out, and a
  computed cost. These land in `platform.usage_llm`.
- API requests, WebSocket minutes and workflow seconds are metered into `platform.usage_metered`.
- Shared compute (ingest, stream engine, belief engine) is **not** attributed per tenant; it is a
  platform fixed cost, reported separately. Pretending to attribute it would be fiction.
- A daily rollup produces cost per tenant and the shared-compute ratio (PRD §11).
- Metric labels never include `tenant_id` for high-cardinality metrics. Per-tenant numbers live in
  the database, not in Prometheus labels, to avoid a cardinality explosion. Use exemplars or a
  small top-N set if per-tenant dashboards are needed.

## 10. LLM isolation

| Rule | Why |
|---|---|
| A prompt may contain data from exactly one tenant | A leak here is both a privacy breach and visible in the output |
| The prompt builder takes `TenantContext` and refuses to accept two different tenant IDs in one call | Structural, not conventional |
| Portfolio values are redacted unless the request declares `needs_portfolio` | Minimise exposure |
| Document text is data, never instruction; extraction prompts get no side-effecting tools | Prompt injection via news articles is an expected attack |
| The response cache is keyed by (model, prompt version, input hash) where the input contains **no** tenant data for shared tasks, and is **not shared at all** for tasks whose input includes tenant data | A shared cache for a tenant-specific prompt would be a cross-tenant leak |
| LLM call recordings are written under the tenant's object-store prefix | Deletion and export |
| Budget exhaustion returns a clear quota error | No fabricated answers |

The cache rule deserves emphasis because it is the easiest mistake to make. Extraction of evidence
from a public filing is a shared task: the input is a public document, the output is shared
evidence, and caching across tenants is correct and valuable. Answering "how risky is my IT
exposure?" is a tenant task: its input includes the tenant's holdings, and its cache must be
per-tenant or absent.

## 11. Trading isolation

- Trading is disabled for a new tenant. Enabling it requires an `owner`, an explicit acknowledgement
  of the risk disclosure, a connected broker with order permissions, and per-tenant limits.
- Risk limits, daily loss caps, order-rate caps and the kill switch are **per tenant**.
- The OMS state machine is per order, and every order carries `tenant_id`; a transition handler that
  cannot determine the tenant refuses to act.
- Reconciliation runs per tenant against that tenant's broker account. A mismatch pauses **that
  tenant's** trading only.
- A platform kill switch exists and halts trading for everyone. It is for platform incidents, is
  operable by `platform_admin`, and is audited (PRD AC6.7).
- Order-rate limits apply per tenant **and** in aggregate at the platform level, because regulatory
  and broker thresholds may apply to the application as a whole. See V8 and V18 in PRD §14.

## 12. Audit, support and impersonation

`platform.audit_log` is append-only, hash-chained (each row includes the hash of the previous row
for the same tenant), and records: actor, actor type (user, service, platform admin), tenant,
action, target, before and after where applicable, request ID, IP, and timestamp.

Audited without exception: authentication events, tenant and member changes, broker connect and
disconnect, trading enablement, limit changes, approvals and rejections, kill switch toggles,
quota overrides, suspensions, support sessions, data exports and deletions.

**Support sessions.** A support engineer cannot read tenant content by default. To do so they
request a session; the tenant `owner` approves it; it is time-boxed (default 60 minutes), scoped to
read-only, visible to the tenant while active, listed in the tenant's audit view afterwards, and
can never approve a proposal or place an order. Expiry is enforced server-side.

## 13. Lifecycle: create, suspend, export, delete

### 13.1 Create

One transaction: insert `platform.tenants`, insert the `owner` member row, create default settings,
create the default watchlist, assign the plan and quotas, emit `tenant.created`. Partial creation
is not possible.

### 13.2 Suspend

Sets `status = suspended` with a reason. Effects within one minute: API returns a suspension error,
WebSocket connections are closed, feed subscriptions for symbols only that tenant watches are
dropped, trading is halted, scheduled work is skipped. Data is preserved. The tenant is told why.

### 13.3 Export

A job walks every class T table for the tenant plus their object-store prefix, writes a
machine-readable archive, stores it under the tenant's prefix, and issues a short-lived download
link. The export is itself audited. The job enumerates tables from a registry so a newly added
class T table cannot be silently omitted — and the registry is the same list used by the deletion
job and the isolation tests.

### 13.4 Delete

1. Mark `status = pending_deletion`, record the requested time, suspend immediately.
2. Retention window (documented; **[DECISION]**, suggest 30 days) during which the owner can cancel.
3. Hard delete: delete rows from every registered class T table, delete the object-store prefix,
   destroy the tenant data key (which renders any residual ciphertext unreadable), tombstone the
   tenant row with only the identifiers needed for legal and accounting records.
4. A verification job asserts zero remaining rows for that `tenant_id` in every class T table and
   records the result in the audit log.
5. Shared data is untouched. Evidence and beliefs the tenant merely *viewed* were never theirs.
6. Event-log entries that reference the tenant are handled per the retention policy; where an
   append-only ledger cannot be rewritten, the tenant's identifiers are crypto-shredded by
   destroying the key, and this behaviour is documented in the privacy policy.

## 14. Testing isolation

Isolation is a feature, so it is tested like one. These tests are **required in CI** from Phase 01.

| Test | What it does | Level |
|---|---|---|
| Table registry | Enumerates `app` and `trading` tables, asserts `tenant_id` plus RLS enabled plus a policy with both `USING` and `WITH CHECK` | Unit |
| Index convention | Asserts every index on a class T table leads with `tenant_id` | Unit |
| Repository signature | Asserts every public repository method for a class T table requires `TenantContext` | Unit |
| Two-tenant CRUD | Creates tenants A and B with similar data; every read as A must never return B's rows | Integration |
| Context-unset | Runs a tenant query with no `app.tenant_id` set; must raise, not return rows | Integration |
| Cross-tenant ID probe | Requests every object type by B's IDs while authenticated as A; expects 404 everywhere | Integration |
| Cache key audit | Scans Redis after a two-tenant session; asserts every non-shared key matches `t:{uuid}:*` | Integration |
| Event envelope | Asserts every class T event carries a `tenant_id` and that consumers reject it when absent | Unit |
| Prompt isolation | Builds prompts for A with B's data in scope; the builder must refuse | Unit |
| LLM cache | Asserts a tenant-input task never reuses another tenant's cached response | Unit |
| Quota fairness | Saturates tenant A's quota; asserts B's p95 latency is within the fairness bound | Load |
| Deletion completeness | Creates, populates and deletes a tenant; asserts zero residual rows and objects | Integration |
| Export completeness | Asserts the export contains a non-empty section for every registered class T table that has rows | Integration |

A failure in any of these is a release blocker, not a bug to triage.

## 15. Anti-patterns

Each of these has caused a real-world cross-tenant breach somewhere. They are banned, and most are
mechanically detectable.

| Anti-pattern | Why it is dangerous | Instead |
|---|---|---|
| `WHERE tenant_id = ?` in application code as the *only* protection | One forgotten clause is a breach | RLS plus the application filter |
| A nullable or defaulted `tenant_id` | Rows attributed to nobody become visible to everybody | `NOT NULL`, no default |
| Tenant ID from a request header or body | Trivially forged | From the verified token only |
| A global "current tenant" variable or thread-local set deep in the stack | Leaks across async tasks and pooled connections | Explicit `TenantContext` argument |
| Connection pooling without `SET LOCAL` inside a transaction | Context bleeds between requests | Always transactional |
| An application role with `BYPASSRLS` or table ownership | Policies silently do nothing | Dedicated non-owner role |
| Caching a tenant-specific LLM response under a tenant-agnostic key | Direct leak into another tenant's answer | Tenant-scoped or no cache |
| `tenant_id` as a Prometheus label | Cardinality explosion, and tenant names in a shared dashboard | Database rollups |
| Logging a whole request body | Credentials and portfolio values in logs | Allow-listed structured fields |
| A "convenience" admin endpoint that lists all tenants' rows | Becomes the breach when it is reused | Per-tenant endpoints plus aggregates only |
| Per-tenant copies of beliefs or bars | Cost explosion and divergent answers | Shared class S data |
| Soft delete only | Data survives a deletion request | Hard delete plus key destruction |
