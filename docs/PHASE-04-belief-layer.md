# Phase 04 — Belief Layer and Live Screener

| Field | Value |
|---------------|------------------------------------------------------------------------------|
| Depends on    | Phase 03 |
| Unlocks       | Phase 05 |
| Release       | R1 — Calibrated core |
| Status        | Not started |
| Estimated size | The largest single phase. The Belief engine is the product's core and its determinism requirements make it unforgiving |
| Demo at end   | Live belief states — scenario probabilities, ranges, regime, confidence, no-edge flag — update in the browser as signals and flow data arrive; every belief links to its evidence; the screener ranks stocks; reliability weights begin updating from resolved forecasts |

---

## Contents

1. [Goal](#1-goal) · 2. [Why this phase exists](#2-why-this-phase-exists) · 3. [Prerequisites](#3-prerequisites) · 4. [Scope](#4-scope) · 5. [Architecture slice](#5-architecture-slice) · 6. [Step-by-step instructions](#6-step-by-step-instructions) · 7. [File structure](#7-file-structure-added-in-this-phase) · 8. [Deliverables](#8-deliverables) · 9. [Acceptance criteria](#9-acceptance-criteria) · 10. [Tests](#10-tests) · 11. [Metrics](#11-metrics-to-record) · 12. [Risks](#12-risks-and-pitfalls) · 13. [Verification](#13-items-to-verify-in-this-phase) · 14. [Outcome log](#14-outcome-log) · 15. [Handoff](#15-handoff-to-phase-05)

---

## 1. Goal

Introduce the evidence-to-belief model: the evidence ledger, the Belief engine, code-only evidence
sources, reliability weights, and the Ranking service behind the live screener.

## 2. Why this phase exists

This is StockSense's identity. Everything before it is plumbing and statistics that any competent
quant library could produce; everything after it is interface and action. The Belief engine is what
makes the product *traceable* — a probability with a list of reasons attached, each reason weighted
by how reliable it has proven to be.

Building it with **deterministic evidence sources only** is a deliberate choice. The engine's maths,
its determinism and its calibration must be provable before any LLM introduces noise that would be
impossible to separate from a bug. When an LLM source is added in Phase 05, the engine is already
known-good, and a regression can be attributed with confidence.

## 3. Prerequisites

- [ ] Phase 03 acceptance criteria met; forecasts issuing and resolving daily.
- [ ] ADR-0008 (correlation discount form) accepted, not merely proposed. The choice between
      `1/n_c` and `1/√n_c` changes every probability the system produces, so it needs a decision
      with a stated rationale and a plan to revisit it with data.
- [ ] V6 re-checked: the specific nselib and jugaad-data endpoints this phase depends on, since both
      are unofficial and V6 already found one broken import.
- [ ] At least one year of daily history with resolved forecasts, so likelihood-ratio tables have
      something to be estimated from.

## 4. Scope

**In scope**

- The evidence schema, ledger tables and projections.
- Code-only evidence producers: quant evidence from Phase 03 outputs, the Technical Analyst's code
  half, and the Flow Scout.
- Likelihood-ratio tables and priors estimated from history.
- The Belief engine: state, update rule, decay, clustering and correlation discount, tempering,
  no-edge evaluation, rate-limited publishing, deterministic mode, and rebuild from the ledger.
- Reliability weights and tempering in the Auditor.
- The Ranking service and screener lists.
- APIs and the frontend: stock page belief view, evidence drawer, challenges placeholder, screener
  panels, dashboard scenario bars.

**Out of scope**

LLM agents and the LLM half of the Skeptic (Phase 05); chat; alerts; trading. The code-only
validation checks that belong to the Belief engine's own ingestion — look-ahead and staleness — are
in scope here, because the engine must not accept invalid evidence even before the Skeptic exists.

**Tenancy.** Everything this phase produces is class S: computed once, identical for every tenant,
no `tenant_id` anywhere. The only tenant-aware work is filtering a screener list to the symbols a
tenant may see, and that filtering happens in the gateway, not in the Ranking service. A
`tenant_id` appearing anywhere in `services/belief_engine` is a design error.

## 5. Architecture slice

[`ARCHITECTURE-v1.md`](archive/ARCHITECTURE-v1.md) §4.7 (deterministic core), §6 (belief engine design in full),
§4.5 (ranking), §4.6 (code analysts); [`TRD.md`](TRD.md) §10 (algorithm), §5.8, §5.15;
[`MULTI-TENANCY.md`](archive/MULTI-TENANCY.md) §3 for the class S rule.

## 6. Step-by-step instructions

### 6.1 Evidence model and ledger

1. Implement the `evidence.created` payload ([`TRD.md`](TRD.md) §6.2) and the domain type
   `EvidenceItem` in `packages/domain`, with invariants as assertions: `direction` in `[-1, 1]`,
   `horizons` non-empty, `half_life` positive, `lr_by_scenario` keys matching the configured
   scenario set, and probabilities absent — evidence carries likelihood ratios, never probabilities.
2. Tables: `ledger.evidence` (append-only, bitemporal) and `projection.evidence_active`, holding
   items whose decayed weight is still non-negligible. The projection exists so the stock page does
   not scan history on every request.
3. Validation at the engine's ingestion boundary, rejecting rather than repairing:
   - `known_time` is not before `valid_time` for an observed fact.
   - The source is registered and has a reliability entry (new sources get a low prior, not an error).
   - A likelihood-ratio table exists for (source, type, strength bucket, horizon, regime).
   - `half_life` is present and within bounds for the type.
   - The item's `valid_time` does not postdate the current snapshot's watermark.
   Each rejection increments `evidence_rejected_total{reason}`, which later becomes the main signal
   of a misbehaving producer.

### 6.2 Likelihood-ratio tables

This is the step that decides whether the engine's numbers mean anything, and it is where the
temptation to invent values is strongest. The rule: **a producer chooses a type and a strength
bucket; it never chooses a number.**

1. For each evidence type (`technical.breakout`, `flow.fii_net_buy_large`,
   `quant.vol_regime_shift`, and so on) and each strength bucket, use the Phase 03 labelled history
   to estimate `P(scenario | evidence)` against the unconditional `P(scenario)`, giving a likelihood
   ratio per scenario, per horizon, per regime.
2. **Shrink toward 1.0 in proportion to sample size.** With thirty observations of a type, the honest
   LR is close to neutral. Store `n_obs` alongside, and expose it in the UI so a user can see that a
   piece of evidence is barely informative.
3. Store as versioned `ledger.lr_tables`, with the version recorded on every belief that used it.
   A re-estimated table is a new version; it does not mutate history.
4. Estimate the priors `L_k^prior(h, r)` the same way, from base rates by horizon and regime.
5. A table whose estimate is indistinguishable from neutral at the chosen confidence level should be
   recorded as neutral rather than as a small effect. Noise presented as a weak signal accumulates
   into a confident wrong answer.

### 6.3 Evidence producers (code only)

1. **Quant evidence** (`services/quant_core/evidence.py`) wraps model outputs: volatility regime
   shifts, distribution skew changes, index regime changes. The model version travels with the item.
2. **Technical Analyst, code half** consumes `market.signals` and maps each to a type and strength
   bucket: breakouts, trend state, VWAP deviation extremes, volume anomalies. The mapping table is
   data, not branching logic, so it can be reviewed and changed without code.
3. **Flow Scout** ingests daily FII and DII net flows, F&O open-interest changes, bulk and block
   deals and the F&O ban list through adapters with health checks and circuit breakers. It publishes
   `flows.raw` first, then evidence derived from it, so the raw record survives even if the
   derivation changes.
4. Every item gets a `cluster_id` identifying the underlying cause, and a `half_life` from the type
   configuration. Clustering for code sources is mechanical: same symbol, same type, same session
   is one cluster. Story-based clustering arrives with news in Phase 05.

### 6.4 Belief engine — state and update

1. **State** per (symbol, horizon), held in memory, persisted as `ledger.belief_versions`, projected
   into `projection.belief_state_current`, with a hot copy in Redis `belief:{symbol}:{h}`.
2. **Update rule** exactly as [`TRD.md`](TRD.md) §10: priors by regime, reliability-weighted,
   cluster-discounted, time-decayed log-likelihood-ratio sum, tempered, then softmax.
3. **Distribution**: the mixture of scenario-conditional components weighted by `p_k`, then the
   conformal adjustment, producing quantiles.
4. **Decay tick**: a clock-driven periodic pass re-evaluates beliefs with no new evidence, because
   a belief based on week-old evidence must drift back toward its prior on its own. Without this,
   stale confidence persists indefinitely and the calibration record will show it.
5. **No-edge evaluation** with explicit reasons, which are published and displayed verbatim.
6. **Rate-limited publishing**: publish when the interval elapses or materiality is exceeded.
7. **Determinism**: process evidence in `(known_time, event_id)` order; fix the order of
   floating-point accumulation; forbid iteration over unordered collections in any path that affects
   output. This last one is the usual cause of a replay diff, and it is worth a dedicated lint.
8. **Rebuild**: a command that reconstructs state from the ledger up to an `as_of`. This is both the
   disaster-recovery path and the strongest correctness test available, since rebuild output must
   equal live state exactly.

### 6.5 Reliability weights (Auditor extension)

1. For each resolved belief-forecast, compute each contributing source's incremental contribution:
   recompute the forecast deterministically with that source's evidence removed, and take the
   difference in log score. This is expensive, which is why it runs at EOD rather than live.
2. Apply Bayesian shrinkage per (source, regime, horizon) toward a prior mean, carrying
   `weight_sd` to reflect sample size; emit `reliability.updated`.
3. The Belief engine applies a weight from its `known_time` forward, never retroactively. A
   retroactive weight would rewrite history and destroy the calibration record's meaning.
4. Report reliability by source and regime, and show it in the UI beside the evidence it affects.

### 6.6 Tempering

The Auditor fits `τ` per (horizon, regime) on rolling windows to minimise log score and ECE, and
emits it as a config change so the Belief engine picks it up and a replay reproduces the value in
force at the time. Tempering is the mechanism that makes the engine's probabilities honest rather
than merely ordered: without it, summing many log-likelihood ratios produces extreme and
badly-calibrated numbers.

### 6.7 Ranking service

1. Implement the lists in [`TRD.md`](TRD.md) §5.8, with each scoring function documented beside its
   code and each list item carrying the reason it ranks — the UI shows that reason, so it cannot be
   an afterthought.
2. Update incrementally on `belief.updated` and `market.signals`, with a periodic full recompute to
   correct any drift from incremental updates.
3. Write to Redis sorted sets and publish `screener.updated`.
4. Lists are computed over the full universe. The gateway filters a list to what a tenant may see
   when serving it, and that filtering never happens in this service.

### 6.8 APIs and frontend

- `GET /v1/stocks/{symbol}` gains beliefs per horizon, regime, confidence, no-edge reasons and
  active evidence.
- `GET /v1/stocks/{symbol}/evidence` and `GET /v1/evidence/{id}`.
- `GET /v1/dashboard` gains belief summaries and screener lists.
- WebSocket channels `belief:{symbol}:{h}` and `screener:*`.
- Frontend ([`UI-SPEC.md`](UI-SPEC.md) §6.3, §6.4): dashboard scenario bars and ranges; the stock
  page's belief, evidence and track-record sections; the evidence drawer with quotes, falsifier and
  cluster; screener panels. The `no edge` state must render as specified — plain text with reasons,
  not a greyed-out row.

## 7. File structure added in this phase

```
services/
├── belief_engine/
│   ├── main.py
│   ├── state.py                 # per (symbol, horizon) state
│   ├── ingest.py                # validation at the boundary
│   ├── update_rule.py           # log-odds, tempering, softmax
│   ├── decay.py                 # half-life decay and the periodic tick
│   ├── clustering.py            # correlation discount
│   ├── distribution.py          # mixture plus conformal
│   ├── no_edge.py
│   ├── publisher.py             # rate limiting and materiality
│   ├── rebuild.py               # reconstruct from the ledger
│   ├── determinism.py           # ordering guarantees and fixed-order accumulation
│   └── Dockerfile
├── analysts/technical/
│   ├── main.py
│   ├── detectors.py             # breakouts, trend, VWAP extremes, volume anomalies
│   └── mapping.py               # signal to (type, strength bucket) — data, not logic
├── scouts/flow/
│   ├── main.py
│   ├── adapters/{nselib_adapter.py,jugaad_adapter.py}
│   ├── health.py                # circuit breaker and source status
│   └── to_evidence.py
├── quant_core/evidence.py
├── auditor/{reliability.py,tempering.py}
└── ranking/
    ├── main.py
    ├── lists/{belief_shift.py,regime_unusual.py,evidence_trend_conflict.py,
    │           strongest_setups.py,no_edge_universe.py}
    └── Dockerfile
packages/
├── schemas/…  evidence_events.py, belief_events.py, reliability_events.py, screener_events.py
└── domain/…   evidence.py, belief.py, reliability.py, lr_table.py
pipelines/jobs/
├── build_lr_tables.py
├── fit_priors.py
└── compute_reliability.py
backend/migrations/
├── 0029_evidence.sql
├── 0030_belief_versions_and_projections.sql
├── 0031_lr_tables_and_priors.sql
└── 0032_reliability_weights.sql
frontend/src/
├── pages/Stock.tsx
├── components/data/{ScenarioBar,RangeBar,RegimeChip,QuantileTable,EvidenceRow}.tsx
└── components/state/NoEdgeBadge.tsx
tests/
├── unit/        update rule, decay, clustering, no-edge, list scoring, LR shrinkage
├── property/    invariants — see §10
├── integration/ signal → evidence → belief → Redis → WebSocket
└── replay/      determinism over recorded sessions; rebuild equals live state
```

## 8. Deliverables

1. The evidence ledger and code-only evidence producers.
2. Likelihood-ratio tables and priors estimated from history, with sample sizes.
3. The Belief engine, with determinism, rebuild and no-edge.
4. Reliability weights and tempering in the Auditor.
5. The live screener.
6. Stock page and dashboard showing beliefs and evidence.

## 9. Acceptance criteria

- [ ] A signal becomes evidence and updates a belief in the browser within the NFR-2 target **[TARGET]**; record the measured p95.
- [ ] Every belief version links to the evidence IDs that produced it, and every evidence item links to raw data or a model output.
- [ ] Rebuilding the engine from the ledger reproduces the current state **exactly**, field for field.
- [ ] Replaying a recorded week twice produces identical belief versions, byte for byte.
- [ ] Property tests pass: probabilities sum to one; neutral evidence (LR = 1) changes nothing; decay is monotonic; five items in one cluster move the belief less than five independent items; no evidence sequence produces a probability outside (0, 1).
- [ ] No-edge fires with correct reasons on synthetic conflicting-evidence fixtures and renders as specified in the UI.
- [ ] Reliability weights are computed for every code source; record how many resolved forecasts were needed before the weights stopped moving materially.
- [ ] Belief-based forecasts are compared against model-only forecasts in the calibration report, and the comparison is published even when beliefs are worse.
- [ ] Screener lists update live, and every item shows the reason it ranks.
- [ ] A flood test of 1,000 evidence items for one symbol in one second produces no more than the rate-limited number of `belief.updated` events.
- [ ] `services/belief_engine` contains no reference to `tenant_id` (asserted by a test).
- [ ] An evidence item with a fabricated or missing LR-table entry is rejected, not defaulted.

## 10. Tests

Beyond the file tree:

**Property tests** are the primary defence here, because the update rule is easy to get subtly
wrong in ways no example test catches. The invariants: probability simplex preserved; neutral
evidence is a no-op; decay monotonic in elapsed time; clustering strictly reduces influence relative
to independent items; adding evidence for scenario `k` never decreases `p_k`; order of arrival does
not change the final state for items with distinct `known_time` values.

**Determinism tests** replay a recorded week twice and diff every belief version. Any diff is a
bug, usually iteration order or floating-point accumulation order.

**Rebuild test** runs the engine live over a replayed period, then rebuilds from the ledger and
asserts equality.

**Adversarial fixtures**: contradictory evidence of equal strength (must produce no-edge, not a
coin flip presented confidently); one cluster dominating total weight; evidence with a `valid_time`
in the future (must be rejected); an evidence storm from a single source.

## 11. Metrics to record

Belief update rate per symbol; no-edge ratio by horizon and regime; event-to-belief p95; calibration
of belief forecasts against model-only forecasts; reliability weight per source over time;
`evidence_rejected_total{reason}`; rebuild duration for the full universe.

## 12. Risks and pitfalls

| Pitfall | Avoidance |
|-----------------------------------------------------|---------------------------------------------------------------------------|
| Double counting correlated evidence | Clusters plus discount, with a property test that proves the reduction |
| LR tables fitted on tiny samples | Shrinkage toward neutral, a minimum `n_obs`, and `n` shown in the UI |
| Inventing LR values to make a source "work" | Producers choose a type and bucket only; a missing table rejects the item |
| Beliefs worse than model-only forecasts | Keep both, publish the comparison, use tempering, and be prepared to fall back |
| Non-determinism from dict or set ordering | Fixed ordering in deterministic mode; a lint against unordered iteration in output paths |
| Retroactive reliability weights rewriting history | Weights apply from their `known_time` forward only |
| Confidence that never decays | The periodic decay tick, tested over a period with no new evidence |
| Flow data source breaking silently | Adapter health, circuit breaker, and an explicit evidence gap on the belief |
| A `tenant_id` creeping into the engine | A test asserts its absence; per-tenant views belong in the gateway |
| Treating no-edge as a failure state | It is a correct answer; it is rendered plainly and counted as a metric, not an error |

## 13. Items to verify in this phase

V6 — the specific flow-data endpoints in use, their current behaviour, and their reliability over a
month of operation rather than a single successful call. ADR-0008's discount form, revisited against
the first month of real clustered evidence.

## 14. Outcome log

| Item | Result |
|-------------------------------------------|--------|
| Belief versus model-only calibration | |
| No-edge ratio by horizon | |
| Reliability weights snapshot | |
| Event-to-belief p95 | |
| Resolved forecasts needed for stable weights | |
| Rebuild equals live state | |
| Replay determinism | |
| Date completed | |

### 14.x Follow-up (2026-11-17): the engine as a service, and measurements

| Item | Result |
|---|---|
| Rebuild equals live state | **Yes, exactly.** `scripts/rebuild_beliefs` recomputed every belief from `ledger.evidence` and the fitted tables in force on a date and matched the batch job's stored beliefs: 150 of 150 on 2026-10-05, 150 of 150 on 2026-06-11, 50 of 50 on 2026-04-17; worst probability gap 2.2e-16 |
| Replay determinism | Two rebuilds of the same input are byte-identical (tested); a recorded week replayed twice is not yet run |
| No-edge ratio | 13 percent of the live engine's current beliefs have no edge on 2026-11-18 (gauge `no_edge_ratio`); by-horizon breakdown not recorded |
| Event-to-belief p95 | Histogram `event_to_belief_seconds` exists; no figure recorded yet |

The belief engine now runs as its own service (`services/belief_engine`), consumes `evidence.created`,
rejects bad evidence with a counted reason, rate-limits publication without losing the final state,
and ticks a decay pass every 15 minutes. The belief-versus-model-only comparison is unchanged (beliefs
are not better than the model alone; see E-36 in `REMAINING-WORK.md`).

## 15. Handoff to Phase 05

Phase 05 needs: the evidence schema and the LR-table mechanism, since LLM evidence types are added
to both; the Belief engine accepting new sources at a low prior reliability; the challenge-handling
hooks that the Skeptic will drive; and the read APIs that agents will call as tools.

## 16. Status update (2026-10-07)

Built: `packages/belief` (evidence producers, likelihood-ratio tables, the update rule, no-edge,
reliability, tempering, publisher), belief persistence in `ledger.belief_versions`, the Skeptic
challenges applied to each belief, `belief_v1` forecasts in the ledger, the screener, and the
evidence endpoint.

Measured on identical forecasts (Oct 2025 to Oct 2026 backfill, 16,850 beliefs): belief Brier is
better at 1 session (0.4030 vs 0.4086) and worse at 20 sessions (0.4505 vs 0.4429). Tempering
fits land near zero, which means the evidence has little out-of-sample value on this data. About 22%
of beliefs are no-edge, mostly from thin-sample downweighting.

Not built: the flow scout (its NSE sources are unverified, V6); live use of the rate-limited
publisher (the class exists and is tested).

### 2026-10-13 update

Built:

- The Redis hot copy of beliefs (`BeliefHotCopy`, `packages/data_access`): `belief:{symbol}:
  {horizon}` as a JSON hash, refreshed by the live EOD belief job (`run_beliefs_for_day`'s
  `hot_copy` argument, wired through `run_eod`'s live path only - never the backfill path, since
  backfilled beliefs are historical and must not overwrite what a live run computed for today).
  Verified against the live database and Redis: reran `backend/scripts/run_eod --date 2026-10-05`
  (a day already in the ledger) and read `belief:ADANIENT:5` back out of Redis with the expected
  probabilities, no-edge reasons and challenges.
- A belief panel on the old dev dashboard (`tools/dev-dashboard/index.html`/`app.js`): a re-rate/
  range/de-rate bar per watchlist symbol, horizon 5, sourced from `GET /v1/dashboard`'s new
  `belief` field on each quote (itself read from the hot copy, not the ledger, so the dashboard
  load stays cheap). The operations page already showed beliefs via its Stock tab; this closes
  the gap on the original page.

Still not built: the flow scout and live use of the rate-limited publisher, both unchanged from
2026-10-07. On the publisher: `BeliefPublisher` rate-limits by wall-clock elapsed time against an
in-process `_last_ms`/`_last_probs`, which only means something for a long-running intraday
process recomputing beliefs on live ticks. The belief job today is a once-a-day batch script
(`backend/scripts/run_eod`) that starts a fresh process each run, so wiring the publisher into it
would reset its state every call and never actually rate-limit anything - a correctness-theatre
integration, not a real one. This stays blocked on the same live-tick prerequisite as the online
HMM regime filter (Phase 03) and is not attempted here.
