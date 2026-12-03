# Phase 08 — Live Trading and Multi-Tenant Launch

| Field | Value |
|---------------|------------------------------------------------------------------------------|
| Depends on    | Phase 07 |
| Unlocks       | Ongoing operation and improvement |
| Release       | R4 — Live trading |
| Status        | Not started |
| Demo at end   | An approved proposal places a real, small order through the broker; its lifecycle is tracked through broker updates; positions reconcile; the kill switch cancels real open orders; every compliance item is documented; and the platform is operationally ready to admit tenants other than the operator |

---

## Contents

1. [Goal](#1-goal) · 2. [Why this phase exists](#2-why-this-phase-exists) · 3. [The two gates](#3-the-two-gates) · 4. [Prerequisites](#4-prerequisites) · 5. [Scope](#5-scope) · 6. [Step-by-step instructions](#6-step-by-step-instructions) · 7. [File structure](#7-file-structure-added-in-this-phase) · 8. [Deliverables](#8-deliverables) · 9. [Acceptance criteria](#9-acceptance-criteria) · 10. [Tests](#10-tests) · 11. [Metrics](#11-metrics-to-record) · 12. [Risks](#12-risks-and-pitfalls) · 13. [Verification](#13-items-to-verify-in-this-phase) · 14. [Outcome log](#14-outcome-log) · 15. [After Phase 08](#15-after-phase-08--ongoing-operation)

---

## 1. Goal

Two things, deliberately in one phase because they share one gate: connect the proven trading path
to a real broker, safely and in stages; and make the platform operationally and legally ready to
serve tenants other than the operator.

## 2. Why this phase exists

This is the only phase where software actions have direct financial consequences, and the only
phase where other people's money, data and legal exposure are involved. It is deliberately last,
deliberately small in software terms, and deliberately gated by verification rather than by
engineering.

Most of the work here is not code. The code — a broker adapter against an interface that already
exists and is already proven — is perhaps a week. The rest is compliance, guards, staged rollout,
runbooks, backup drills and the discipline to step back a stage when something goes wrong.

## 3. The two gates

Both must be passed, and they are independent. Passing one does not imply the other.

### Gate A — Live trading (for the operator's own account)

Requires: Phase 07 complete with zero breaches over the full paper period; V8 fully verified and
documented; V1–V3 re-checked at the go-live date; a written go-live and rollback plan; and live
risk limits set far below paper limits.

This gate is about the operator trading their own account through their own software. It is a
narrow, well-understood case.

### Gate B — Multi-tenant launch (admitting other people)

Requires: **V15, V16, V17 and V18 answered**, each by a competent source — V15 and V16 by lawyers,
V17 in writing from each data source where obtainable, V18 from the broker. Plus the operational
readiness in §6.7 onward: backups with a tested restore, an incident process, support tooling, a
status page and published internal SLOs.

**These two gates are not ordered.** Gate A can be passed while Gate B is open: the operator trades
their own account and nobody else has access. Gate B can be passed while Gate A stays closed: other
people use the research product and nobody trades through it at all.

**If V15 concludes that registration is required and not held**, the product ships in
**research-only mode**: trade proposals disabled at the platform level, no directional
recommendations, and the feature flag that enables proposals stays off. That is a real product — the
beliefs, evidence, calibration, screener, chat and alerts are all intact — and it is the safe
default. Everything in Phases 00–06 serves it, and Phase 07's work is not wasted, because the
operator can still use it for their own account under Gate A.

Nothing in this document is legal advice, and the answers to V15–V18 must not be inferred from
documentation, from a language model, or from what other products appear to do.

## 4. Prerequisites

### For Gate A

- [ ] Phase 07 acceptance criteria met, including the full paper-trading period with zero breaches.
- [ ] **V8 fully verified and documented**: the current SEBI retail algo framework as it applies to
      this use, and the broker's current requirements — algo identification, static IP registration,
      order-rate thresholds.
- [ ] V1, V2 and V3 re-checked at the go-live date, not at the date they were first researched.
- [ ] A written go-live plan and rollback plan, reviewed.
- [ ] Live risk limits set far below paper limits for the initial stage.

### For Gate B

- [ ] **V15** — registration requirements for serving beliefs, forecasts, screeners or proposals to
      third parties, answered by a qualified Indian securities lawyer.
- [ ] **V16** — data-protection obligations, answered by privacy counsel.
- [ ] **V17** — each data source's terms for use in a product served to third parties, in writing
      where obtainable. This includes re-reading V5 and V7, which were closed for personal use only.
- [ ] **V18** — the broker's API terms for a third-party application connecting many users'
      accounts, and the registration that requires.
- [ ] **V19** — production data-store choices with backups, point-in-time recovery and a **completed
      restore drill**, not merely a configured backup.
- [ ] V10 re-read: the Redpanda BSL and TimescaleDB TSL restriction on reselling the software as a
      hosted service, against this product's shape.
- [ ] ADR-0020 (production deployment target) accepted.

## 5. Scope

**In scope**

- Compliance implementation and documentation per the V8 and V15–V18 findings.
- The real broker adapter implementing the Phase 07 interface.
- Order-update ingestion and live reconciliation, including external positions.
- Environment separation and startup guards for `live`.
- Staged go-live with explicit stage gates.
- Runbooks, incident process and live monitoring.
- Launch readiness: backups and restore drill, SLOs, status page, support tooling, admin surface,
  onboarding polish, the billing seam.

**Out of scope**

Automatic, no-approval execution — it stays disabled unless a separate ADR, a review and extended
evidence justify it. Derivatives execution. Payment processing (the seam is built; the provider is
not integrated).

## 6. Step-by-step instructions

### 6.1 Compliance implementation

1. Translate the updated `docs/research/regulation.md` and the V15–V18 answers into concrete
   requirements. From V8 these are likely to include: a static egress IP if required, registered
   with the broker; any algo or order tagging the broker requires; order-rate limits set well below
   any regulatory threshold; and order audit-trail retention.
2. Write `docs/compliance.md` listing **every** requirement, its source, and how it is met. A
   requirement without a named source is not a requirement, and a requirement without an
   implementation is an open item.
3. Add automated checks that run at startup in `live` mode and **refuse to start** on failure — for
   example an egress IP check. A compliance control that depends on remembering is not a control.
4. If V15 requires registration and it is not held, set the platform feature flag that disables
   proposals, document it in `compliance.md`, and make the research-only mode explicit in the UI
   rather than silently absent.

### 6.2 Broker adapter

1. Implement `place_order`, `modify_order`, `cancel_order`, `get_order`, `get_orders`,
   `get_positions` and `get_holdings` against the Phase 07 interface, using the official SDK.
   **[VERIFY]** method names and parameters against current documentation rather than against the
   version in training data or an example from a blog.
2. Map OMS order types, validity and product types to broker equivalents, and **reject unsupported
   combinations before sending** rather than discovering them in a rejection.
3. Client-side rate limiting, and this retry rule: **never auto-retry a `place_order` whose outcome
   is unknown.** Query the order status first. A network timeout after submission is the classic
   duplicate-order bug, and the only safe response is to find out what happened.
4. An error taxonomy: network error with unknown outcome, broker rejection, validation error — each
   mapping to a defined OMS transition. An unclassified error must fail closed.
5. Tag orders with the StockSense client order ID where the broker supports it **[VERIFY]**.
6. Per-tenant credentials come from the Phase 01 envelope path; the adapter receives a short-lived
   session, never the stored secret.

### 6.3 Order updates

1. Subscribe to broker order updates by WebSocket or postback **[VERIFY]** the mechanism; fall back
   to polling.
2. Translate updates into OMS transitions, handling out-of-order and duplicate updates idempotently.
   Broker updates arrive out of order in practice, and a state machine that assumes ordering will
   corrupt its own state.
3. Monitor update latency and gaps. A missing terminal update leaves an order stuck, which is a
   reconciliation problem rather than a silent one only if the gap is detected.
4. Route each update to the right tenant by broker connection, and fail closed if the tenant cannot
   be determined.

### 6.4 Live reconciliation

1. Every N minutes during the session and at the close, compare OMS orders and positions with the
   broker's, per tenant.
2. Any mismatch: soft kill for that tenant, alert, record in `trading.reconciliations`, and require
   an audited manual resolution.
3. Detect manual trades placed outside StockSense and import them as external positions, so exposure
   checks remain correct. A user who buys on their phone and then receives a proposal sized against
   stale exposure is a safety failure, not an inconvenience.

### 6.5 Environment guards

1. `live` mode requires: an explicit configuration flag, a separate credential set, a startup
   confirmation that prints the limits and the target account, and passing compliance checks.
2. The `local` and `replay` environments **cannot** load live credentials — enforced by the settings
   layer, not by convention.
3. Every trading surface shows `LIVE` or `PAPER` prominently, and the live approval dialog requires
   typing the symbol ([`UI-SPEC.md`](UI-SPEC.md) §6.8).

### 6.6 Staged go-live

| Stage | Entry condition | Limits |
|:-----:|-------------------------------------------------|---------------------------------------------------------------|
| L0 — Dry run | Everything above complete | The live adapter in shadow mode: builds broker requests, logs them, sends nothing; compared against SimBroker decisions |
| L1 — Single order | L0 clean for several sessions **[DECISION]** | One order, minimum size, from a manually triggered proposal |
| L2 — Tiny sizes | L1 fully reconciled | Very small per-trade and daily limits |
| L3 — Normal limits | A defined number of clean sessions, no incidents **[DECISION]** | The limits in `docs/trading-policy.md` |

Any incident returns to the previous stage. This rule only works if it is written down before the
first incident, because afterwards there is always a reason why this particular incident does not
count.

### 6.7 Backups, recovery and the restore drill

1. Point-in-time recovery for Postgres, with a documented RPO and RTO **[DECISION]**.
2. Object-store versioning and lifecycle rules.
3. A **restore drill**: restore to a scratch environment, run the isolation suite against it, verify
   a known tenant's data is intact and complete, and record how long it took. A backup that has
   never been restored is a hypothesis.
4. Document what is *not* recoverable: Redis hot state (rebuildable), in-flight workflows
   (Temporal's own durability), and the tenant data keys — whose loss makes the ciphertext
   permanently unreadable, which is a feature for deletion and a catastrophe if mishandled. Key
   backup and custody need an explicit, written decision.

### 6.8 Operational readiness

1. **SLOs**, measured and published internally: API availability during market hours, tick-to-screen
   p95, alert delivery latency, and the error budget each implies.
2. **A status page**, updated from monitoring rather than by hand, because the first thing a user
   does when the product looks broken is look for confirmation.
3. **An incident process**: severity definitions, who is called, the communication template, and the
   post-mortem requirement. `docs/runbooks/suspected-data-leak.md` is the one to write first, because
   it is the incident with the worst consequences and the least room for improvisation.
4. **Support tooling**: the admin surface from [`TRD.md`](TRD.md) §7.1, consented support sessions,
   and a tenant-metadata view with content redacted by default.
5. **Onboarding polish**: the first-run experience must work with no broker connection, and the
   empty states must say what to do next ([`UI-SPEC.md`](UI-SPEC.md) §13).
6. **The billing seam**: plans, quotas, usage metering and cost attribution are complete and
   reconciled daily; a payment provider is explicitly deferred. The seam is what makes deferral
   safe.
7. **A legal and policy surface**: terms of service, privacy policy, the risk disclosure shown
   before trading is enabled, and the grievance contact if V16 requires one. These are written with
   counsel, not drafted from templates.

### 6.9 Monitoring for live

Alerts on: any broker rejection spike, order-update gaps, reconciliation mismatch, daily loss
approaching a limit, kill-switch toggles, compliance-check failures, token expiry approaching,
`tenant_context_missing_total` above zero, isolation-suite failure, and authentication failure
spikes.

A pre-session checklist, automated as a job: token valid, feed connected, compliance guards passing,
limits loaded, kill switch off, reconciliation clean, backups current. It runs before every session
and refuses to report ready if any item fails.

### 6.10 Runbooks

Write and **walk through once each**, in `docs/runbooks/`: `token-refresh.md`, `feed-down.md`,
`reconciliation-mismatch.md`, `stuck-order.md`, `kill-switch.md`, `llm-outage.md`,
`database-recovery.md`, `tenant-data-request.md`, `suspected-data-leak.md`,
`incident-template.md`. A runbook that has never been followed is a draft.

## 7. File structure added in this phase

```
services/oms/
├── brokers/<provider>/
│   ├── broker.py
│   ├── mapping.py              # OMS ↔ broker types, products, validity
│   ├── errors.py               # error taxonomy
│   ├── rate_limit.py
│   └── order_updates.py        # WebSocket, postback or polling ingestion
├── reconciliation/{live_job.py,external_positions.py}
└── guards/{environment.py,compliance_checks.py}
docs/
├── compliance.md
└── trading-policy.md           # updated with live limits
ops/
├── go-live-plan.md
├── rollback-plan.md
├── oncall.md
├── runbooks/*.md
└── incidents/
infra/
├── compose/docker-compose.live.yml
├── k8s/{base,overlays/{staging,production}}/      # ADR-0020
├── scripts/{preflight_live,restore_drill}
└── grafana/dashboards/{live-trading.json,platform-cost.json,tenants-quotas.json}
frontend/src/
├── pages/settings/{Members.tsx,Usage.tsx,Data.tsx}
└── pages/admin/*.tsx
legal/
├── terms-of-service.md
├── privacy-policy.md
└── risk-disclosure.md
tests/
├── unit/        mapping, error taxonomy, rate limiter, update idempotency
├── integration/ the adapter against a mocked broker API with recorded responses
├── fault/       network drop after place_order → status query, never a duplicate
├── shadow/      L0 comparison reports
└── dr/          restore drill verification, including the isolation suite on restored data
```

## 8. Deliverables

1. The broker adapter with order updates and an error taxonomy.
2. Live reconciliation including external positions.
3. `docs/compliance.md` and the automated guards.
4. Staged go-live completed to at least L2, with reports.
5. Runbooks, the incident process and live monitoring.
6. Backups with a completed, timed restore drill.
7. SLOs, a status page and support tooling.
8. The legal and policy surface, written with counsel.
9. The billing seam, reconciled daily.

## 9. Acceptance criteria

### Gate A — live trading

- [ ] `docs/compliance.md` lists every V8 requirement with its source and its implementation.
- [ ] Live mode refuses to start if any guard fails.
- [ ] L0 shadow mode shows broker requests identical in intent to SimBroker decisions, reported.
- [ ] A network failure after `place_order` never results in a duplicate order, proven by a fault test against a mocked API.
- [ ] An L1 order is placed, updated, filled and reconciled end to end.
- [ ] The kill switch cancels real open orders, tested at L1 or L2 with a far-from-market limit order.
- [ ] Reconciliation catches a manual trade placed outside StockSense and imports it as an external position.
- [ ] Out-of-order and duplicate broker updates are handled idempotently, proven by a test.
- [ ] Every runbook is written and has been walked through once.
- [ ] The pre-session checklist job runs and refuses to report ready when an item fails.

### Gate B — multi-tenant launch

- [ ] **V15 answered in writing by a qualified lawyer**, and the answer is recorded in `compliance.md` along with what it permits and forbids.
- [ ] **V16, V17 and V18 answered**, each with its source.
- [ ] If registration is required and not held, proposals are disabled at the platform level and the product ships in research-only mode, documented and visible in the UI.
- [ ] The restore drill is complete: a timed restore, the isolation suite passing on restored data, and a verified tenant's data intact.
- [ ] The full isolation suite passes against the production configuration, not only against the test configuration.
- [ ] SLOs are defined, measured and visible; the status page updates from monitoring.
- [ ] A consented support session can be requested, approved, used read-only, expires on time, and appears in the tenant's audit view.
- [ ] A tenant can export their data and receive a complete archive, and can delete their account with the verification job reporting zero residuals.
- [ ] Terms of service, privacy policy and the risk disclosure are published, and the disclosure is shown before trading can be enabled.
- [ ] Per-tenant cost is reconciled daily against provider invoices within a documented tolerance.
- [ ] Onboarding completes in under 60 s with no broker connection (NFR-16).
- [ ] A load test at the target tenant count meets the fairness bound (NFR-15).

## 10. Tests

Beyond the tree:

**The duplicate-order fault test** is the single most important test in this phase. Simulate every
failure mode around submission: timeout before the broker receives it, timeout after it receives it
but before responding, a response lost in transit, a process crash between submission and recording.
In every case the invariant is exactly one order, and the mechanism is the deterministic client
order ID plus status-query-before-retry.

**Shadow-mode comparison** over several sessions, reporting every divergence between what the live
adapter would have sent and what the SimBroker decided. A divergence is a finding, not noise.

**The restore drill** is a test: restore, run the isolation suite, verify a tenant's data, record
the duration.

**A multi-tenant soak** at the target tenant count, with synthetic tenants generating realistic
load, running for a full simulated session, checking fairness, memory growth and queue stability.

## 11. Metrics to record

Order acknowledgement latency; rejection reasons and rates; reconciliation results; live slippage
against the simulation; incidents and time to resolve; stage reached and dates; restore drill
duration; cost per tenant against invoices; SLO attainment during market hours.

## 12. Risks and pitfalls

| Pitfall | Avoidance |
|-----------------------------------------------------|---------------------------------------------------------------------------|
| Duplicate orders on retry | Status-query-before-retry; deterministic client order IDs; the dedicated fault test |
| **Launching without the regulatory answer** | Gate B is explicit; research-only mode is the documented fallback; the question goes to a lawyer |
| Treating a plausible answer as a verified one | V15–V18 require a named competent source, recorded in `compliance.md` |
| Simulation and live diverging | Shadow mode; slippage comparison; one code path |
| Credential compromise | Separate live credentials; per-tenant envelope encryption; audit on every unwrap |
| A backup that has never been restored | The restore drill is an acceptance criterion |
| Losing a tenant data key | Explicit, written custody and backup decision; the consequence is permanent data loss |
| Complacency after early success | Staged limits; an incident returns to the previous stage, agreed in advance |
| Out-of-order broker updates corrupting state | Idempotent, order-independent update handling, tested |
| Exposure checks wrong because of manual trades | External position import |
| Launching with no incident process | Runbooks walked through; severities and communication templates written first |
| Cost drifting past revenue unnoticed | Daily reconciliation of attributed cost against invoices |

## 13. Items to verify in this phase

V1, V2, V3 and V8 — all re-verified at the go-live date rather than relied on from Phase 00.
V15–V19, all blocking Gate B. The order-update mechanism and the SDK method signatures, against
current documentation. V10 re-read for the hosted-service restriction.

## 14. Outcome log

| Item | Result |
|-------------------------------------------|--------|
| V8 requirements implemented | |
| V15 answer and what it permits | |
| V16, V17, V18 answers | |
| Stage reached, with dates | |
| Incidents and resolutions | |
| Live versus simulated slippage | |
| Restore drill duration and result | |
| Isolation suite on production configuration | |
| SLO attainment, first month | |
| Cost per tenant versus invoices | |
| Date completed | |

## 15. After Phase 08 — ongoing operation

| Cadence | Activity |
|-----------|-------------------------------------------------------------------------------------------|
| Daily | Pre-session checklist; reconciliation review; cost and quota review; alert quality triage |
| Weekly | Calibration review; reliability weights review; incident review; support queue review |
| Monthly | Model retraining evaluation through the promotion gate; policy review by replay; dependency upgrades; backup restore spot-check |
| Quarterly | Re-verify broker and regulatory requirements; re-read data-source terms; a full restore drill; an isolation-suite audit against production; a security review |
| Annually | Transcribe the next year's NSE holiday calendar into `packages/config` before January |

Backlog candidates, in rough order of value: a considered frontend enhancement pass (the UI was
deliberately minimal — see [`UI-SPEC.md`](UI-SPEC.md) §15); more evidence sources; a universe tier
upgrade; options data as evidence; a native mobile client; physical isolation for any tenant that
requires it; and multi-member workspace features if tenants actually ask for them.

Two things that should **not** be on the backlog without their own ADR, review and extended
evidence: automatic no-approval execution, and any cross-tenant aggregate shown to users.

## 16. Status update (2026-10-07)

Built, and deliberately not connected to any live order: `LiveGuards` (every refusal reason is named),
an adapter that tags orders and never places a duplicate after a lost reply (tested against a fake
client), an update ledger that ignores duplicate and stale broker updates, the pre-session checklist
(run against the live database; currently NOT READY because yesterday's bar is not loaded), the
compliance register (`docs/compliance.md`), and five runbooks.

Not done, and not claimed: Gate A items that need a live account (an L1 order end to end, real
kill-switch cancellation, broker-side reconciliation, the walk-through of the runbooks); and all of
Gate B, which needs written legal answers (V15, V16, V18), data-source terms (V17), a restore drill
(V19), and the multi-tenant architecture in `docs/MULTI-TENANCY.md`. The system remains single-user.

### 2026-10-13 update

Built, from the pure-engineering backlog:

- A frontend enhancement pass per `docs/UI-SPEC.md` §15, applied to what actually exists
  (`tools/dev-dashboard`'s two static debug pages - `frontend`, the real product frontend §15
  describes, has not been built in any phase yet, so most of §15's hooks - generated API types,
  `components/state/`, a copy module - have nothing to attach to). Enhancement hook 1 ("all
  styling flows through tokens.css") does apply today: `tools/dev-dashboard/tokens.css` now holds
  the colour palette both pages had independently duplicated, as CSS custom properties. Verified
  in Chrome: both pages, and the full signed-in operations UI (screener, proposals, alerts),
  render identically to before.
- Dependency upgrades: same-major-version patch/minor bumps only (asyncpg, boto3/botocore,
  fastapi, httptools, numpy, the opentelemetry stack, pydantic/pydantic-core, pyjwt, starlette,
  uvicorn, uvloop, websockets, plus dev tools). Deliberately left alone: `mlflow-skinny` (2.x to
  3.x), `pandas` (2.x to 3.x), `protobuf` (6.x to 7.x), `cachetools` (5.x to 7.x) and
  `importlib-metadata` (8.x to 9.x) - all major-version jumps with real surface area this session
  didn't have room to validate properly. Verified: the full test suite (785 passed), ruff/mypy
  clean across every package, service and script.

Not built, and explicitly not attempted: isolation-suite audit tooling. This is genuinely
blocked, not skipped for convenience - `docs/MULTI-TENANCY.md` describes the multi-tenant
architecture (tenant-scoped rows, RLS policies, `tenant_context_missing_total`) an isolation
suite would audit, and none of it exists in this codebase yet; the system is still single-user
(`DEFAULT_USER_ID` is a fixed sentinel, per `services/gateway/src/stocksense_gateway/main.py`'s
own docstring). An isolation suite needs tenant isolation to audit - building a stub audit tool
against a single-tenant system would not test anything real, and building the actual multi-tenant
architecture first is its own large, cross-cutting project (schema migrations across every
`ledger`/`market`/`trading`/`docs` table, RLS policies, an identity system), not a backlog item.
Revisit once `docs/PRD.md`'s multi-tenant v2 work actually lands.
