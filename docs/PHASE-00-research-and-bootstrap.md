# Phase 00 — Research and Bootstrap

| Field | Value |
|---------------|------------------------------------------------------------------------------|
| Depends on    | — |
| Unlocks       | Phase 01 |
| Release       | R0 — Plumbing |
| Status        | **Done** (2026-09-22). Re-opened for four v2 research items, see §3.2 |
| Demo at end   | Verified external constraints, accepted ADRs, and an empty monorepo that builds, lints, type-checks and tests green in CI |

---

## 1. Goal

Replace assumptions with verified facts, record every significant decision as an ADR, and stand up
a monorepo that builds. Nothing analytical is built here. The output is knowledge plus a skeleton.

## 2. Why this phase exists

Every later phase depends on facts about things outside the codebase: broker limits, token
lifecycles, data-source terms, library maintenance status, licences. Discovering one of those late
can invalidate weeks of work — a feed that caps instruments per connection changes the ingestion
design, and a library that is unmaintained changes the modelling design. The cost of checking is
hours; the cost of not checking is a rewrite.

The same logic now applies to the v2 multi-tenant scope, where the unverified facts are legal
rather than technical, and the cost of being wrong is higher.

## 3. Prerequisites

### 3.1 Original

- [x] A broker account or documented access path for market data.
- [x] Python 3.11+ and Docker available locally.
- [x] A GitHub repository with Actions enabled.

### 3.2 Re-opened for v2 (multi-tenant)

PRD v2 turns multi-tenancy from a non-goal into a core requirement. That introduces questions
Phase 00 never asked, and they are **blocking for launch, not for building**:

- [ ] **V15** — whether distributing beliefs, forecasts, screeners or trade proposals to third
      parties in India requires SEBI registration, and what disclosure, qualification,
      record-keeping and audit obligations follow. **Must be answered by a qualified Indian
      securities lawyer.** Nothing in this repository constitutes legal advice, and this question
      must not be answered by reading documentation or asking a language model.
- [ ] **V16** — data-protection obligations for Indian users: consent, retention, breach
      notification, grievance officer.
- [ ] **V17** — whether each data source's terms permit use in a product served to third parties.
      This re-opens **V5** (exchange terms) and **V7** (news terms), both of which were closed on
      the basis of personal use only.
- [ ] **V18** — whether the broker's API terms permit a third-party application to connect many
      users' accounts, and what registration that requires.
- [ ] **V20** — LLM provider terms on retention of, and training on, submitted content when that
      content belongs to third-party users.
- [ ] **V10 re-check** — Redpanda's BSL and TimescaleDB's TSL both permit self-hosting but restrict
      resale as a hosted service. Serving StockSense to other users is not obviously resale of
      *infrastructure*, but it is close enough to the line to warrant a reading before launch.

Build order is unaffected: Phases 01–07 can proceed in full while these are open, because they are
buildable for a single tenant and testable with synthetic tenants. Only Phase 08's launch gate
depends on them.

## 4. Scope

**In scope:** verification of external constraints; ADRs for every foundational decision; monorepo
skeleton with packaging, lint, type checking, test harness and CI; conventions document.

**Out of scope:** any service logic, any model, any UI.

## 5. Architecture slice

None. This phase produces documents, decisions and a build system.

## 6. Step-by-step instructions

### 6.1 Verify external constraints

For each item in [`TRD.md`](TRD.md) §19, find the primary source, record the finding with a date
and a link in `docs/research/<topic>.md`, and mark the register entry Done with a pointer. A
finding without a date is worthless six months later, because the underlying fact changes.

Rules that proved their value here: prefer the vendor's own documentation over a blog post; test
the library rather than trusting its README; record what you could *not* confirm as explicitly as
what you could.

### 6.2 Write the ADRs

| ADR | Subject | Status |
|------|--------------------------------------------------|---------------|
| 0001 | Monorepo and packaging | accepted |
| 0002 | Pinned stack versions | accepted |
| 0003 | Kafka client library | accepted |
| 0004 | Stream processing approach | accepted |
| 0005 | Agent framework | accepted |
| 0006 | LLM gateway | **proposed** — provider and model for v1 not finalised |
| 0007 | Horizons and scenarios | accepted |
| 0008 | Correlation discount form | **proposed** — revisit after Phase 04 data |
| 0009 | Universe tier | accepted |
| 0010 | Data sources for news, filings and flows | accepted |
| 0011 | Database migration tool | accepted |
| 0012 | Market-data provider abstraction | accepted |

New ADRs required by v2, written in the phase that needs them rather than all here:

| ADR | Subject | Written in |
|------|------------------------------------------|------------|
| 0013 | Tenancy model: shared schema with RLS | Phase 01 |
| 0014 | Authentication and session design | Phase 01 |
| 0015 | Per-tenant secret encryption and key management | Phase 01 |
| 0016 | Quota model and enforcement points | Phase 01 |
| 0017 | Frontend stack for the minimal UI | Phase 02 |
| 0018 | Quantile model library choice | Phase 03 |
| 0019 | Deep-analysis cache sharing across tenants | Phase 06 |
| 0020 | Production deployment target | Phase 08 |

### 6.3 Bootstrap the monorepo

1. uv workspace at the root with `packages/*`, `services/*` and `replay` as members.
2. Ruff (line length 100, rules `E`, `F`, `I`, `UP`, `B`, `SIM`) and mypy in strict mode.
3. pytest with `--import-mode=importlib`; Hypothesis available.
4. A `Makefile` exposing `setup`, `lint`, `typecheck`, `test`, `up`, `down`, `migrate`, `topics`,
   `run`, `stop`, `status`, `reset`.
5. `.env.example` listing every setting with a comment and no secret.
6. pre-commit hooks: ruff, ruff-format, mypy, and a secret scanner.
7. CI running lint, type check and tests on every push.

### 6.4 Write the conventions

`docs/conventions.md`: naming for services, topics, tables and packages; UTC storage with IST
display; UUIDv7 identifiers; structured logging fields; fail-closed error handling; commit message
format; branch strategy. These are small decisions whose cost is only in inconsistency, so they are
settled once, here.

## 7. File structure after this phase

See [`FOLDER-STRUCTURE.md`](FOLDER-STRUCTURE.md) §1 for the full target. After Phase 00 the
repository has the root files, `docs/` with the documentation set and `adr/`, empty `packages/*`
with `py.typed` markers, `services/sample`, and `infra/` with a Compose file.

## 8. Deliverables

1. `docs/research/*.md` with dated, sourced findings.
2. Twelve ADRs, each accepted or explicitly proposed with a reason.
3. A monorepo that passes `make lint && make typecheck && make test`.
4. `docs/conventions.md`.
5. A green CI pipeline.

## 9. Acceptance criteria

- [x] Every Phase-00-due item in the verification register is Done or explicitly deferred with a reason.
- [x] Every required ADR exists and is accepted, or is proposed with the open question stated.
- [x] `make lint && make typecheck && make test` passes locally and in CI.
- [x] `.env.example` covers every setting and contains no secret.
- [x] No credential is committed; the secret scanner runs in pre-commit.
- [ ] **v2:** V15–V18 and V20 are opened in the register with named owners. *(Open — they exist in the register; no owner is assigned.)*

## 10. Tests

A trivial test in `services/sample` proving the harness works, and a lint test asserting no module
calls `datetime.now()` directly.

## 11. Metrics to record

CI run time, number of verification items closed, number closed as "uncertain".

## 12. Risks and pitfalls

| Pitfall | Avoidance |
|--------------------------------------------|-------------------------------------------------------------|
| Accepting a blog post as a primary source | Cite the vendor's documentation, with the date read |
| Deciding by default rather than by ADR | Any choice a later phase could reasonably question gets an ADR |
| Pinning nothing, or pinning everything twice | Pin in the lockfile; record only the rationale in ADR-0002 |
| Treating legal questions as technical ones | V15–V18 go to a lawyer; a plausible-sounding answer from any other source is worse than no answer |
| Bootstrapping for too long | The skeleton exists to be filled; it is not the product |

## 13. Items to verify in this phase

V1, V5, V10, V14 (closed). V15–V18 and V20 opened for v2 and tracked to Phase 08's launch gate.

## 14. Outcome log (fill in when done)

| Item | Result |
|---|---|
| Universe tier chosen | T2 — Nifty 50 (ADR-0009). Broker instrument limits do not constrain this choice (Nifty 50 uses ~1.7% of a single WebSocket connection's 3,000-instrument budget, Nifty 500 only ~17%); the deciding factors are TimescaleDB write volume and LLM evidence-extraction cost, kept bounded at T2 while the pipeline is unproven. |
| Horizons confirmed | Intraday nowcast, 1d, 5d, 20d; scenarios `rerate`/`range`/`derate` on `±k·σ_h`, `k=1.0` uniform starting threshold, to be tuned per horizon/regime after Phase 03 calibration data (ADR-0007). |
| Kite limits found | ₹500/month per API key (REST + historical + WebSocket, no separate tiers). WebSocket: 3,000 instruments/connection, 3 connections/key. Access tokens expire daily ~06:45–07:30 IST, manual re-login required (no refresh token). Historical minute-bar lookback capped at 60 days/request (longer for coarser intervals; 2000 days for daily). Orders: 10 req/s, 400/min, 5,000/day, max 25 modifications/order. Full detail in `docs/research/broker.md`. |
| Architecture changes required | None forced. Two new infra requirements surfaced (not architecture changes): (1) Phase 08's broker adapter needs a stable/static egress IP for SEBI's algo-trading static-IP-whitelisting rule (`docs/research/regulation.md`); (2) `nselib`'s `cash_market` submodule is broken on import in the current release — use `nselib.nsdl_fpi` for FPI flow instead, and pin `xlrd>=2.0.1` alongside `nselib` (`docs/research/nse-libraries.md`). Both are adapter-level/config-level items, absorbed by the existing "unofficial sources degrade gracefully" design principle. |
| Date completed | 2026-09-23 |

## 15. Handoff to Phase 01

Phase 01 needs: accepted ADRs 0001–0003, pinned versions (0002), the repo skeleton, CI, and
conventions (IDs, time handling, naming).
