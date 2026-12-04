# StockSense — Product Requirements Document (PRD)

| Field | Value |
|------------------|------------------------------------------------------------|
| Product          | StockSense |
| Document         | PRD |
| Version          | v2 — multi-tenant product |
| Status           | Draft |
| Owner            | Prajwal |
| Last updated     | 2026-10-06 |
| Supersedes       | PRD v1 (single-user; multi-tenancy was a non-goal) |
| Related          | [`ARCHITECTURE-v1.md`](archive/ARCHITECTURE-v1.md), [`TRD.md`](TRD.md), [`MULTI-TENANCY.md`](archive/MULTI-TENANCY.md), [`UI-SPEC.md`](UI-SPEC.md), [`PHASE-00`–`PHASE-08`](README.md) |

> **What changed in v2.** v1 scoped StockSense as a single-user personal system and listed
> multi-tenancy as an explicit non-goal. v2 makes **multi-tenancy a core requirement from the
> start**: every stored row, event, cache key, quota and API response is tenant-scoped, and the
> product is designed for many independent users with their own watchlists, broker connections,
> alert rules and (optionally) trading. The analytical core — evidence, beliefs, calibration — is
> unchanged.
>
> **Regulatory caveat, read before building toward launch.** Serving market analysis, forecasts or
> trade suggestions to *other people* in India is a materially different regulatory position from
> running the same software for yourself. SEBI regulates research analysts and investment advisers,
> and a product that distributes recommendations to third parties may require registration,
> qualifications, disclosures and record-keeping. **I have not verified which rules apply to this
> product, and nothing in this document is legal advice.** Verification item **V15** (§14) tracks
> this, it is a prerequisite for the public-launch gate in Phase 08, and it should be answered by a
> qualified Indian securities lawyer, not inferred from documentation. Until it is answered, treat
> every multi-tenant capability as buildable but not launchable.

---

## Contents

1. [Vision](#1-vision)
2. [Problem statement](#2-problem-statement)
3. [Goals](#3-goals)
4. [Non-goals](#4-non-goals)
5. [Users and roles](#5-users-and-roles)
6. [Core product concepts](#6-core-product-concepts)
7. [Tenancy model](#7-tenancy-model)
8. [Features and requirements](#8-features-and-requirements)
9. [Plans, quotas and fair use](#9-plans-quotas-and-fair-use)
10. [UX principles](#10-ux-principles)
11. [Success metrics](#11-success-metrics)
12. [Release plan](#12-release-plan)
13. [Risks and mitigations](#13-risks-and-mitigations)
14. [Compliance, legal and disclaimers](#14-compliance-legal-and-disclaimers)
15. [Open product questions](#15-open-product-questions)

---

## 1. Vision

StockSense is a real-time finance bot for Indian equities that tells each user not just *what* it
thinks about a stock, but *how sure it is*, *why*, and *how reliable it has been before*.

It combines live market data, exchange filings, news and institutional flows through a team of
specialised agents, converts everything into traceable evidence, maintains a calibrated belief
about each stock, and is honest enough to say "no edge" when the evidence does not support a view.

The analytical core is **shared** across all tenants — market data, models, beliefs and calibration
are computed once per symbol and are not user-specific. What is **per-tenant** is everything
personal: watchlists, alert rules, conversations, broker connections, portfolio, proposals, orders
and usage. This split is what makes the product economical to run for many users and is the single
most important architectural consequence of v2 (see [`MULTI-TENANCY.md`](archive/MULTI-TENANCY.md) §3).

## 2. Problem statement

Existing tools and open-source AI finance agents typically:

1. Produce a single prediction or a confident verdict without a calibrated measure of uncertainty.
2. Let LLMs generate numbers, making outputs non-reproducible and sometimes fabricated.
3. Never check whether their past confidence matched reality, so they never learn to be less
   (or more) confident.
4. Are built around US data sources and do not fit NSE/BSE realities (F&O ban lists, circuit
   limits, promoter pledges, bulk and block deals, FII/DII flows).
5. Update end-of-day or on request, not continuously while the market moves.
6. Offer no isolation or auditability when more than one person uses them, so they cannot be run
   as a product without rebuilding the data layer.

## 3. Goals

| ID  | Goal | Phase it is first met |
|-----|---------------------------------------------------------------------------------------|:---------------------:|
| G1  | **Live analysis** — while the market is open, the app reflects price moves and new evidence within seconds | 02 |
| G2  | **Calibrated uncertainty** — stated probabilities and intervals match observed frequencies over time | 03 |
| G3  | **Traceability** — every number and claim links to the evidence and raw data behind it | 04 |
| G4  | **Honesty** — explicit "no edge" when evidence conflicts or uncertainty is too wide | 04 |
| G5  | **Conversational access** — ask questions in natural language, get evidence-cited answers | 05 |
| G6  | **Discovery** — a live screener that surfaces stocks worth attention | 04 |
| G7  | **Safe action** — alerts and trade proposals with layered safety and human approval | 06, 07 |
| G8  | **Self-improvement** — the system measurably learns which evidence to trust in which regime | 04 |
| G9  | **Tenant isolation** — no tenant can read, infer or affect another tenant's data, and this is proven by tests | 01 |
| G10 | **Operable as a product** — self-service onboarding, per-tenant quotas and cost attribution, support tooling, incident runbooks | 01, 06, 08 |

## 4. Non-goals

Carried from v1 unless marked **changed**:

- Beating the market or guaranteeing returns. Success is calibration and usefulness, not alpha.
- High-frequency or latency-sensitive trading strategies.
- ~~Multi-user SaaS, billing or public sign-up~~ — **changed in v2**: multi-tenancy, self-service
  onboarding and billing seams are in scope. Payment processing itself is deferred (§9).
- Options strategy construction and derivatives execution (F&O *data* is used as evidence only).
- Native mobile apps. The web app is responsive; the API is designed so native clients can be added.
- Elaborate visual design. The UI is deliberately minimal (see [`UI-SPEC.md`](UI-SPEC.md)); it is
  built to be enhanced later, not to impress now.
- Managing other people's money, pooled funds, or discretionary trading on someone else's behalf.
  Each tenant's trading, if enabled at all, happens through that tenant's own broker account under
  that tenant's own approval.
- Acting as a signal-distribution or tip service.

## 5. Users and roles

### 5.1 Primary persona — "the builder-investor"

A technically strong individual investor in Indian equities who holds positions via a supported
broker, follows a watchlist, understands probability and wants uncertainty rather than verdicts,
researches during market hours, and will only allow automated trading with explicit approval and
hard risk limits.

### 5.2 Secondary persona — "the analyst-observer"

A user who wants the research surface only: beliefs, evidence, calibration and alerts, with no
broker connection and no trading. This is the default for new sign-ups and the lowest-risk
configuration, both regulatorily and operationally.

### 5.3 Roles

Roles are **per tenant**, except platform roles which are global.

| Role | Scope | Can do |
|---------------------|----------|-------------------------------------------------------------------------------------------|
| `owner` | Tenant | Everything in the tenant: billing, members, broker connections, trading settings, deletion |
| `trader` | Tenant | Approve and reject proposals, toggle the tenant kill switch, manage watchlists and alerts |
| `member` | Tenant | Read beliefs, evidence, calibration; chat; manage own alert rules; no trading actions |
| `viewer` | Tenant | Read-only; no chat (costs money), no alert rules, no trading |
| `platform_admin` | Global | Operate the platform: health, quotas, tenant suspension, support impersonation (audited, consented) |
| `platform_support` | Global | Read platform health and a tenant's *metadata* (plan, quota, errors) — never their positions, conversations or credentials, unless the tenant grants a time-boxed support session |

Rules that are not negotiable:

- A single-member tenant is the common case; the role model must not add friction for it. A new
  sign-up creates a tenant with one `owner` and nothing else to configure.
- `platform_admin` impersonation requires an explicit, time-boxed, tenant-approved support session,
  writes an audit record visible to the tenant, and can never place an order or approve a proposal.
- No role, including `platform_admin`, can read a tenant's broker credentials in plaintext.

## 6. Core product concepts

| Concept | User-facing meaning |
|-----------------|------------------------------------------------------------------------------|
| Belief state | "Here is what I think, with probabilities, for the next N days" |
| Scenario | A named outcome: Re-rating / Range-bound / De-rating |
| Forecast range | For example "80% range: −6% to +8% over 20 trading days" |
| Regime | Calm / Trending / Stressed, with probability |
| Evidence | The facts and signals behind a belief, each with source and freshness |
| Challenge | A Skeptic objection: "news is single-source", "data is stale" |
| No edge | "I do not have a reliable view right now" |
| Track record | How well-calibrated StockSense has been for this kind of call |
| Tenant | One account boundary: its own data, members, quotas and broker connections |
| Workspace | The user-facing name for a tenant in the UI |

## 7. Tenancy model

Full technical treatment in [`MULTI-TENANCY.md`](archive/MULTI-TENANCY.md). The product-level rules:

| # | Rule |
|----|-----------------------------------------------------------------------------------------------------|
| T1 | Every tenant-owned row carries `tenant_id`, and reads go through row-level security, not application filters alone |
| T2 | Shared analytical data (bars, features, evidence, beliefs, forecasts, calibration) is **global**, not duplicated per tenant |
| T3 | A tenant's broker credentials, portfolio, conversations, proposals and orders are **never** shared, aggregated across tenants, or used to train anything |
| T4 | Any cross-tenant aggregate shown to users (for example "most-watched stocks today") must be explicitly designed, documented, and k-anonymous; by default none exist |
| T5 | Every tenant has quotas; a heavy tenant cannot degrade another tenant's latency (noisy-neighbour isolation) |
| T6 | Tenant deletion is a real, complete, verifiable erasure with a documented retention window |
| T7 | LLM prompts carry only the requesting tenant's data, and portfolio values are redacted unless the question needs them |
| T8 | Trading is **off** for a new tenant and must be enabled deliberately, per tenant, with its own limits |

## 8. Features and requirements

Priority: **P0** required for the first usable release, **P1** required for a complete product,
**P2** later. Every acceptance criterion marked **[TARGET]** is a design goal, not a measurement.

### F0 — Accounts, workspaces and onboarding (P0, Phase 01)

**User stories**

- As a new user, I sign up, land in my own empty workspace, and understand what to do first.
- As an owner, I invite a teammate and give them a role.
- As a user, I connect my broker account for market data and (optionally) trading, and I can
  disconnect it at any time.
- As a user, I can export everything the product holds about me, and delete my account.

**Acceptance criteria**

- AC0.1 Sign-up creates exactly one tenant with the creator as `owner`; no shared default tenant exists.
- AC0.2 Every API request resolves a tenant from the caller's credentials; a request with no tenant context is rejected, never defaulted.
- AC0.3 An authenticated user of tenant A receives `404`, not `403`, for an object belonging to tenant B, so IDs do not leak existence.
- AC0.4 Broker credentials are encrypted with a per-tenant data key; no endpoint, log or LLM prompt ever returns them.
- AC0.5 Disconnecting a broker stops that tenant's feed subscriptions and trading within one minute and is audited.
- AC0.6 Account export produces a machine-readable archive of all tenant-owned data within the documented SLA.
- AC0.7 Account deletion removes tenant-owned data within the documented retention window, and a verification job proves no orphan rows remain.
- AC0.8 Onboarding works with **no** broker connection: a user can reach a useful screen using shared market data alone.

### F1 — Live dashboard and screener (P0, Phase 02 then 04)

**User stories**

- As a user, when I open the app during market hours, I see my watchlist with live prices and each stock's current belief summary.
- As a user, I see live screener lists: largest belief shifts, unusual activity for the regime, evidence-versus-trend conflicts, strongest calibrated setups.
- As a user, outside market hours, I see the last close, overnight evidence and pre-open context.

**Acceptance criteria**

- AC1.1 The initial dashboard loads from a single snapshot request.
- AC1.2 Price updates reach the screen within the Instant target ([`ARCHITECTURE-v1.md`](archive/ARCHITECTURE-v1.md) §3.1) **[TARGET]**.
- AC1.3 Screener lists update without a page refresh and show "as of" timestamps.
- AC1.4 Market status (pre-open, open, closed, holiday) is always visible.
- AC1.5 A stock flagged "no edge" is shown as such, never hidden or recoloured as neutral.
- AC1.6 Two tenants watching the same symbol receive the same belief data and the same push latency; neither can observe the other's watchlist.

### F2 — Stock page (P0, Phase 04)

**User stories**

- As a user, I open a stock and see its belief state per horizon, forecast ranges, regime, evidence list, active challenges and track record.
- As a user, I can click any piece of evidence to see its source, time and what would falsify it.

**Acceptance criteria**

- AC2.1 Cached numbers render immediately; deep analysis streams in progressively.
- AC2.2 Every displayed number has a provenance link (evidence IDs to raw data).
- AC2.3 Scenario probabilities always sum to 100% (plus or minus rounding).
- AC2.4 Each LLM-written summary shows its age and the snapshot it was based on.

### F3 — Chat analyst (P0, Phase 05)

**User stories**

- As a user, I ask natural-language questions about stocks, sectors, my holdings or the market.
- As a user, follow-up questions keep context ("and its peers?").
- As a user, if my question is ambiguous, the bot asks one clarifying question.

**Acceptance criteria**

- AC3.1 Answers stream token by token.
- AC3.2 Every numeric claim in an answer comes from a tool call to deterministic services; the answer cites evidence IDs.
- AC3.3 If needed data is unavailable or stale, the answer says so explicitly.
- AC3.4 The bot never states a probability it did not receive from the Belief engine.
- AC3.5 Answers include a "not investment advice" footer where recommendations are implied.
- AC3.6 A chat turn for tenant A never includes any data belonging to tenant B; a red-team test attempts this and fails.
- AC3.7 Chat consumption counts against the tenant's quota, and the user can see their remaining quota.

### F4 — Alerts (P1, Phase 06)

**User stories**

- As a user, I define alert rules ("de-rating probability on any holding rises above 40%", "regime flips to Stressed for Nifty", "high-severity filing on a watchlist stock").
- As a user, I receive alerts in an in-app notification centre in real time, and optionally by email.

**Acceptance criteria**

- AC4.1 Alerts fire on belief, regime and evidence changes, not only price thresholds.
- AC4.2 Each alert links to the belief change and evidence that caused it.
- AC4.3 Alerts are de-duplicated and rate-limited per rule, and per tenant in aggregate.
- AC4.4 Alerts persist and can be marked read.
- AC4.5 Alert evaluation for one tenant's rules cannot delay another tenant's alerts beyond the documented fairness bound.

### F5 — Deep analysis (P1, Phase 06)

**User stories**

- As a user, I trigger a deep analysis of a stock and watch it build: data, analysts, skeptic, belief update, narrative.

**Acceptance criteria**

- AC5.1 Runs as a durable workflow; a service restart does not lose progress.
- AC5.2 Progress events stream to the UI stage by stage.
- AC5.3 Results are cached with snapshot ID and age; a cached result computed for another tenant may be served, because deep analysis reads only shared data.
- AC5.4 LLM cost per run is tracked, attributed to the requesting tenant, and capped by that tenant's budget.

### F6 — Trade proposals and approvals (P1 paper, P2 live; Phases 07–08)

**User stories**

- As a user, StockSense proposes trades when beliefs cross my configured thresholds.
- As a user, I approve or reject each proposal in-app; nothing executes without approval.
- As a user, I can hit a kill switch that halts all of my trading instantly.

**Acceptance criteria**

- AC6.1 Every proposal shows rationale, belief state, risk check results, Skeptic challenges, size, limits and expected range of outcomes.
- AC6.2 Risk limits are enforced in code and cannot be overridden by any agent.
- AC6.3 Paper trading uses the same code path as live, differing only in the broker adapter.
- AC6.4 Live orders are reconciled against the broker; mismatches raise an alert and pause that tenant's trading.
- AC6.5 Full audit trail for every order state transition.
- AC6.6 Risk limits, kill switch and trading enablement are **per tenant**; one tenant's breach never affects another's trading.
- AC6.7 A platform-wide kill switch exists, is operable by `platform_admin`, halts all trading for all tenants, and is audited.

### F7 — Calibration transparency (P0, Phase 03 then 04)

**User stories**

- As a user, I see how well-calibrated StockSense has been overall, per horizon, per regime and per evidence source.

**Acceptance criteria**

- AC7.1 Reliability diagrams, interval coverage and Brier/CRPS over rolling windows.
- AC7.2 Each stock page shows the relevant track record.
- AC7.3 Metrics are computed only from forecasts issued before outcomes were known.
- AC7.4 Calibration is shared data: every tenant sees the same honest track record, including when it is poor.

### F8 — Portfolio awareness (P1, Phase 06)

**User stories**

- As a user, StockSense knows my holdings and answers with them in mind ("your exposure to IT rose after today's move").

**Acceptance criteria**

- AC8.1 Holdings are synced read-only on a schedule and on demand, per tenant.
- AC8.2 Portfolio data is encrypted at rest and never sent to an LLM beyond what the question needs.
- AC8.3 Portfolio sync failures for one tenant are isolated and surfaced to that tenant only.

### F9 — Replay and backtest (P0 internal, Phase 01 onward)

**User stories**

- As the builder, I can replay any recorded period through the full system and get identical results, and evaluate model changes before promoting them.

**Acceptance criteria**

- AC9.1 Replaying the same period twice produces byte-identical belief outputs in deterministic mode.
- AC9.2 Replays run faster than real time.
- AC9.3 Promotion of a new model requires a replay report showing calibration no worse than current.
- AC9.4 Replay runs in an isolated namespace and can never write to production tenant data.

### F10 — Platform operations and admin (P1, Phases 01, 06, 08)

**User stories**

- As a platform admin, I see system health, per-tenant usage and cost, and error rates.
- As a platform admin, I can suspend a tenant that is abusing the service, and the tenant is told why.
- As a support engineer, I can diagnose a tenant's problem without reading their private data.

**Acceptance criteria**

- AC10.1 A tenant's LLM cost, API calls, WebSocket connections and storage are measurable and attributable.
- AC10.2 Suspension takes effect within one minute, stops billing-relevant usage, and preserves data.
- AC10.3 Support surfaces show metadata and error traces with tenant content redacted by default.
- AC10.4 An audit log records every administrative action against a tenant, is tamper-evident, and is visible to the tenant for actions affecting them.

## 9. Plans, quotas and fair use

Quotas exist for cost control and for noisy-neighbour isolation, not primarily for monetisation.
The enforcement mechanism is required from Phase 01; the specific numbers are a
**[DECISION]** and should be set from measured costs after Phase 05.

| Dimension | Why it is limited | Enforced where |
|---------------------------|--------------------------------------------------|-------------------------|
| Symbols watched | Feed subscriptions and per-symbol compute | Gateway and tick ingest |
| Chat turns per day | LLM cost | LLM gateway budgets |
| Deep analyses per day | LLM cost and workflow capacity | Conductor and Temporal |
| Alert rules | Sentinel evaluation cost | Gateway |
| Alerts delivered per hour | Notification cost and user sanity | Sentinel |
| WebSocket connections | Push gateway memory | Push gateway |
| API requests per minute | Fairness | Gateway |
| Storage (conversations, documents) | Database growth | Retention jobs |
| Trading | Risk | Per-tenant trading settings |

Rules:

- Exceeding a quota degrades gracefully with a clear message naming the quota and when it resets.
  It never produces a 500, a silent truncation, or a fabricated answer.
- Quota state is per tenant and visible to the tenant.
- A free tier must be usable without a broker connection and without any LLM spend, so that
  shared research surfaces remain accessible when budgets are exhausted.
- Billing integration (a payment provider, invoices, tax) is **out of scope** for Phases 00–08.
  What is in scope is the *seam*: plans, quotas, usage metering and cost attribution, so a
  payment provider can be added later without touching the data model.

## 10. UX principles

1. **Uncertainty is first-class.** Ranges and probabilities are shown before any directional word.
2. **Freshness is always visible.** Every number and summary has an "as of" timestamp.
3. **Evidence is one click away.** No claim without a path to its source.
4. **"No edge" is a valid answer**, displayed plainly.
5. **Calm by default.** Alerts are for material belief changes, not every tick.
6. **Nothing irreversible without approval.**
7. **Minimal by intent.** Dense, quiet, typographic; no decoration that does not carry
   information. The UI is a thin client over the API and is expected to be redesigned later.
   Details in [`UI-SPEC.md`](UI-SPEC.md).
8. **The product never flatters the user or itself.** Poor calibration is shown as prominently as
   good calibration.

## 11. Success metrics

| Metric | Definition | Target |
|---------------------------|---------------------------------------------------------------------------|---------------------------|
| Interval coverage | Share of outcomes inside stated 80% intervals, rolling 60 trading days | Within 75–85% **[TARGET]** |
| Calibration error | Expected calibration error of scenario probabilities | Improves over baseline **[TARGET]** |
| Tick-to-screen latency | p95 from tick receipt to UI update | ≤ 1 s **[TARGET]** |
| Event-to-belief latency | p95 from news/filing ingestion to belief update | ≤ 10 s **[TARGET]** |
| Market-hours availability | Share of market minutes with live data flowing | ≥ 99% **[TARGET]** |
| Answer grounding | Share of numeric claims in chat traceable to tool outputs | 100% **[TARGET]** |
| Reproducibility | Replay determinism checks passing | 100% **[TARGET]** |
| Risk-limit breaches | Orders executed that violate a configured limit | 0 **[TARGET]** |
| Cross-tenant leaks | Isolation test failures, or any incident where one tenant saw another's data | 0, non-negotiable |
| Cost per active tenant | Infrastructure plus LLM spend divided by monthly active tenants | Below plan price **[TARGET]** |
| Shared-compute ratio | Share of total compute spent on shared analysis rather than per-tenant work | High and rising **[TARGET]** |

Targets are design goals, not measured results. Revise after Phase 03 and Phase 05 measurements.

## 12. Release plan

| Release | Phases | User-visible capability | Tenancy milestone |
|------------------------|--------|--------------------------------------------------------------|---------------------------------------------|
| R0 — Plumbing | 00–02 | Live prices in the browser | Tenant model, auth, isolation tests in place |
| R1 — Calibrated core | 03–04 | Belief states, forecast ranges, screener, calibration page | Per-tenant watchlists and quotas |
| R2 — Finance bot | 05–06 | Chat, deep analysis, alerts, portfolio | Per-tenant LLM budgets and notifications |
| R3 — Paper trading | 07 | Proposals, approvals, simulated execution | Per-tenant risk limits and kill switch |
| R4 — Live trading | 08 | Approved live orders; controlled multi-tenant launch | Launch gate: V15 answered, ops runbooks |

A private beta with a handful of invited tenants is possible from R1, provided the V15 answer
permits it and the beta terms are explicit that outputs are research, not advice.

## 13. Risks and mitigations

| Risk | Impact | Mitigation |
|-------------------------------------|------------------------------|---------------------------------------------------------------------------|
| Regulatory status of serving others | Launch blocked, legal exposure | V15 answered by a lawyer before any public launch; research-only mode as the fallback product |
| Cross-tenant data leak | Fatal to trust | RLS, tenant-scoped repositories, isolation tests in CI, fuzzing with two tenants, no cross-tenant aggregates by default |
| Unofficial NSE data wrappers break | Missing filings and flows | Adapter interface, multiple sources, health checks, graceful degradation |
| Broker feed or API limits change | Reduced universe or cost | Provider abstraction, scaling tiers, watchlist priority, per-tenant subscription accounting |
| LLM hallucination | Wrong evidence | Structured outputs, source-quote validation, Skeptic, no LLM numbers |
| LLM cost scaling with tenants | Unsustainable unit economics | Shared analysis, caching, per-tenant budgets, cheap models for classification and extraction |
| Overconfidence | Bad decisions | Auditor, tempering, conformal intervals, no-edge flag |
| Look-ahead bias | Misleading backtests | Bitemporal data, injected clock, replay determinism tests |
| Adversarial or corrupted inputs | Runaway exposure | Skeptic sensitivity checks, hard risk limits, kill switch |
| Noisy neighbour | Degraded experience | Per-tenant quotas, separate task queues, fairness bounds, load tests with many tenants |
| Scope and complexity overload | Project stalls | Strict phase gates; each phase delivers a working demo |
| Credential leakage | Account compromise | Per-tenant encryption keys, secrets manager, least privilege, audit logs |
| One tenant's broker breach blamed on us | Reputational | Read-only by default, trading opt-in, clear scope documentation, no credential storage beyond what the broker flow requires |

## 14. Compliance, legal and disclaimers

**Status: unresolved and gating.** This section records what must be answered, not answers.

| ID | Item | Must be answered by | Needed by |
|-----|---------------------------------------------------------------------------------------------|---------------------------------|-----------|
| V15 | Whether distributing beliefs, forecasts, screeners or trade proposals to third parties in India requires SEBI registration (research analyst, investment adviser, or neither), and what disclosures, qualifications, record-keeping and audit obligations follow | A qualified Indian securities lawyer | Before any non-personal use, and before Phase 08's launch gate |
| V16 | Obligations as a data processor for Indian users under the applicable data-protection law, including consent, retention, breach notification and grievance officer requirements | Lawyer or privacy counsel | Before public launch |
| V17 | Whether each data source's terms permit use in a product served to third parties, as opposed to personal use: exchange data, news feeds, unofficial NSE libraries, broker data | Source terms, in writing where possible | Before public launch |
| V18 | Whether the broker's API terms permit a third-party application to connect many users' accounts, and what registration that requires | Broker's API terms and support | Before Phase 08 |
| V8 | SEBI retail algo framework as it applies to automated order placement, including algo identification, static IP and order-rate thresholds | SEBI circulars, broker notices | Phases 07–08 |

Unconditional product rules, independent of the answers above:

- Every surface that states a view carries a "not investment advice" disclaimer.
- StockSense never claims expected returns, win rates or performance.
- Trading is per-tenant, opt-in, in the tenant's own broker account, with the tenant's own approval
  for every order.
- If V15 concludes that registration is required and it is not held, the product ships in
  **research-only mode**: no trade proposals, no directional recommendations, and the feature flag
  that enables proposals stays off at the platform level.

## 15. Open product questions

1. Stock universe for live coverage per plan: watchlist only, Nifty 50, or Nifty 500?
2. Forecast horizons: proposed 1, 5 and 20 trading days plus an intraday nowcast — confirm.
3. Scenario set: proposed `rerate / range / derate` — confirm or refine per horizon.
4. Which evidence sources are in the first release (news providers, filings, flows)?
5. Trade sizing policy and risk limit defaults, and which of them a tenant may raise.
6. Which broker is supported first for market data versus for trading, and whether a tenant may
   use one broker for data and another for execution.
7. Whether tenants may have more than one member at launch, or whether multi-member workspaces are
   deferred (the role model supports it; the onboarding complexity may not be worth it initially).
8. Free-tier shape: which capabilities are available with no broker connection and no LLM spend.
9. Whether any cross-tenant aggregate is ever shown; default is none (rule T4).
10. Data retention per tenant for conversations, documents and orders.
