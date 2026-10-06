# Phase 04 — Belief Layer and Live Screener

| Field | Value |
|---|---|
| Depends on | Phase 03 |
| Unlocks | Phase 05 |
| Release | R1 — Calibrated core |
| Demo at end | Live belief states (scenario probabilities, ranges, regime, confidence, no-edge flag) update in the browser as signals and flow data arrive; every belief links to its evidence; the live screener ranks stocks; reliability weights start updating from resolved forecasts |

---

## 1. Goal

Introduce the evidence → belief model: the evidence ledger, the Belief engine, code-only evidence
sources (quant, technical, flows), reliability weights, and the Ranking service that powers the
live screener.

## 2. Why this phase exists

This is StockSense's core identity. Building it with deterministic evidence sources first means
the Belief engine's math, determinism and calibration can be validated before any LLM introduces
noise.

## 3. Prerequisites

- [ ] Phase 03 acceptance criteria met; forecasts resolving daily.
- [ ] ADR 0008 (correlation discount form) drafted.
- [ ] V6 re-checked (nselib/jugaad-data endpoints you plan to use).

## 4. Scope

**In scope**
- Evidence schema, ledger tables, projections.
- Evidence producers (code only): Quant evidence (from Phase 03 outputs), Technical Analyst (code
  part), Flow Scout (FII/DII, F&O OI, bulk/block deals, ban list).
- Likelihood-ratio calibration tables for each evidence type.
- Belief engine: state, update rule, decay, clustering/correlation discount, tempering, no-edge,
  rate-limited publishing, rebuild from ledger.
- Reliability weights in the Auditor.
- Ranking service and screener lists.
- APIs and dev page: stock page belief view, evidence list, screener.

**Out of scope**
- LLM agents, Skeptic (LLM part), chat, alerts, trading. (Code-only Skeptic checks that belong
  to the Belief engine's own validation — look-ahead, staleness — are included.)

## 5. Architecture slice

Belief engine (§4.7, §6), Ranking service (§4.5), Flow Scout and Technical Analyst (§4.6, code
parts), reliability weights (TRD §10), flows 5.2 and 5.7.

## 6. Step-by-step instructions

### 6.1 Evidence model and ledger
1. Implement `evidence.created` payload (TRD §6.2) and domain `EvidenceItem`.
2. Tables: `ledger.evidence`, `projection.evidence_active` (items with non-negligible decayed
   weight).
3. Validation rules at ingestion into the Belief engine: `known_time ≥ valid_time`-consistency,
   known source, LR table exists for (source, type, strength bucket), half-life present.

### 6.2 Likelihood-ratio tables
1. For each evidence type (e.g. `technical.breakout`, `flow.fii_net_buy_large`,
   `quant.vol_regime_shift`), estimate historical frequency of each scenario given the evidence vs
   unconditional → LR per scenario, per horizon, per regime, using the Phase 03 labelled history.
2. Shrink estimates toward 1.0 when sample sizes are small (store `n_obs`).
3. Store as versioned tables `ledger.lr_tables`; evidence producers only choose the type and
   strength bucket — never the LR value itself.

### 6.3 Evidence producers (code)
1. **Quant evidence** — wraps model outputs: volatility regime shifts, distribution skew changes,
   index regime changes.
2. **Technical Analyst (code)** — breakouts, trend state, VWAP deviation extremes, volume anomalies
   (from `market.signals`), each mapped to a type + strength bucket.
3. **Flow Scout** — daily FII/DII net flows, F&O open interest changes, bulk/block deals, F&O ban
   list, via adapters with health checks and circuit breakers; emit `flows.raw` then evidence.
4. Each item gets `cluster_id` (same underlying cause/story) and `half_life` from type config.

### 6.4 Belief engine
1. State per (symbol, horizon) in memory; persisted as `ledger.belief_versions` and
   `projection.belief_state_current`; hot copy in Redis `belief:{symbol}:{h}`.
2. Update rule (ARCHITECTURE §6.2 / TRD §10): priors from Phase 03 base rates by regime,
   reliability-weighted, cluster-discounted, time-decayed log-LR sum, tempered, softmax.
3. Distribution: mixture of scenario-conditional components → conformal adjustment → quantiles.
4. Periodic decay tick (Clock-driven) re-evaluates beliefs without new evidence.
5. No-edge evaluation with reasons.
6. Rate-limited publishing: `BELIEF_PUBLISH_INTERVAL_MS` + materiality threshold.
7. Issue `forecast.issued` from beliefs at EOD cadence (these become the forecasts the Auditor
   scores, alongside pure-model forecasts for comparison).
8. Deterministic mode (TRD §10 step 8).
9. Rebuild command: reconstruct state from ledger events up to `as_of`.

### 6.5 Reliability weights (Auditor extension)
1. For each resolved belief-forecast, compute each contributing source's incremental contribution
   (e.g. log-score with vs without that source's evidence, recomputed deterministically).
2. Bayesian shrinkage per (source, regime, horizon) → `reliability.updated`.
3. Belief engine consumes `reliability.updated` (effective from its `known_time`).
4. Report: reliability by source and regime.

### 6.6 Tempering
Auditor fits τ per (horizon, regime) on rolling windows to minimise log score/ECE; emits as config
change; Belief engine applies.

### 6.7 Ranking service
1. Lists (TRD §5.8) with scoring functions documented in code.
2. Incremental updates on `belief.updated` / `market.signals`; periodic full recompute.
3. Redis sorted sets; `screener.updated` → push gateway.

### 6.8 APIs and dev page
- `/v1/stocks/{symbol}`: belief per horizon, regime, confidence, no-edge reasons, active evidence.
- `/v1/stocks/{symbol}/evidence`, `/v1/evidence/{id}`.
- `/v1/dashboard`: adds belief summaries and screener lists.
- WebSocket channels `belief:{symbol}`, `screener:*`.
- Dev page: belief bars per scenario, ranges, no-edge badge, evidence list, screener panels.

## 7. File structure added in this phase

```
services/
├── belief_engine/
│   ├── main.py
│   ├── state.py                # per (symbol, horizon) state
│   ├── update_rule.py          # log-odds, softmax, tempering
│   ├── decay.py
│   ├── clustering.py           # correlation discount
│   ├── distribution.py         # mixture + conformal
│   ├── no_edge.py
│   ├── publisher.py            # rate limiting, materiality
│   ├── rebuild.py
│   └── Dockerfile
├── analysts/
│   └── technical/
│       ├── main.py
│       ├── detectors.py        # breakouts, trend, vwap extremes, volume anomalies
│       └── mapping.py          # signal → evidence type + strength bucket
├── scouts/
│   └── flow/
│       ├── main.py
│       ├── adapters/
│       │   ├── nselib_adapter.py
│       │   └── jugaad_adapter.py
│       ├── health.py
│       └── to_evidence.py
├── quant_core/
│   └── evidence.py             # model outputs → evidence
├── auditor/
│   ├── reliability.py
│   └── tempering.py
└── ranking/
    ├── main.py
    ├── lists/
    │   ├── belief_shift.py
    │   ├── regime_unusual.py
    │   ├── evidence_trend_conflict.py
    │   ├── strongest_setups.py
    │   └── no_edge_watchlist.py
    └── Dockerfile
pipelines/jobs/
├── build_lr_tables.py
└── fit_priors.py
packages/
├── schemas/src/stocksense_schemas/   evidence_events.py, belief_events.py, reliability_events.py, screener_events.py
└── domain/src/stocksense_domain/     evidence.py, belief.py, reliability.py, lr_table.py
infra/migrations/
├── 0013_evidence.sql
├── 0014_belief_versions_and_projections.sql
├── 0015_lr_tables_and_priors.sql
└── 0016_reliability_weights.sql
tests/
├── unit/        update rule, decay, clustering, no-edge conditions, list scoring
├── property/    probs sum to 1; adding neutral evidence (LR=1) changes nothing; decay monotonic;
│                duplicate evidence in same cluster has less effect than independent evidence
├── integration/ signal → evidence → belief → Redis → WS
└── replay/      belief determinism over recorded sessions; rebuild == live state
```

## 8. Deliverables

1. Evidence ledger and code-only evidence producers.
2. LR tables and priors estimated from history.
3. Belief engine with determinism, rebuild, no-edge.
4. Reliability weights and tempering in the Auditor.
5. Live screener.
6. Stock page and dashboard showing beliefs and evidence.

## 9. Acceptance criteria

- [ ] Belief updates visible live in the browser within NFR-2 target after a signal **[TARGET]**.
- [ ] Every belief version links to evidence IDs; every evidence item links to raw data or model
      outputs.
- [ ] Property tests for belief invariants pass.
- [ ] Rebuilding the Belief engine from the ledger reproduces current state exactly.
- [ ] Replaying a recorded week twice gives identical belief versions.
- [ ] No-edge fires with reasons on synthetic conflicting-evidence tests and appears in the UI.
- [ ] Reliability weights are computed for all code sources after enough resolved forecasts
      (record how many were needed).
- [ ] Belief-based forecasts are compared with model-only forecasts in the calibration report.
- [ ] Screener lists update live and each item explains why it is ranked.

## 10. Tests

See file tree. Additionally: a "flood" test sending 1,000 evidence items for one symbol in a second
must not produce more than the rate-limited number of `belief.updated` events.

## 11. Metrics to record

Belief update rate, no-edge ratio by horizon, calibration of belief forecasts vs model-only,
reliability weights by source, event-to-belief latency.

## 12. Risks and pitfalls

| Pitfall | Avoidance |
|---|---|
| Double counting correlated evidence | Clusters + discount; property test |
| LR tables fitted on tiny samples | Shrinkage toward 1; minimum `n_obs`; show uncertainty |
| Beliefs worse than model-only forecasts | Keep both; Auditor comparison; tempering; fall back if needed |
| Non-determinism from dict/set ordering or parallelism | Fixed ordering in deterministic mode; tests |
| Flow data source breaks | Adapter health, circuit breaker, beliefs mark evidence gap |

## 13. Items to verify in this phase

V6 (flow data endpoints and reliability).

## 14. Outcome log

| Item | Result |
|---|---|
| Belief vs model-only calibration | |
| No-edge ratio | |
| Reliability weights snapshot | |
| Event-to-belief p95 | |
| Date completed | |

## 15. Handoff to Phase 05

Phase 05 needs: the evidence schema and LR-table mechanism (LLM evidence types will be added), the
Belief engine accepting new sources with low prior reliability, challenge handling hooks, and read
APIs the agents will call as tools.

## 16. Status update (2026-10-07)

Built: `packages/belief` (evidence producers, likelihood-ratio tables, the update rule, no-edge,
reliability, tempering, publisher), belief persistence in `ledger.belief_versions`, the Skeptic
challenges applied to each belief, `belief_v1` forecasts in the ledger, the screener, and the
evidence endpoint.

Measured on identical forecasts (Oct 2025 to Oct 2026 backfill, 16,850 beliefs): belief Brier is
better at 1 session (0.4030 vs 0.4086) and worse at 20 sessions (0.4505 vs 0.4429). Tempering
fits land near zero, which means the evidence has little out-of-sample value on this data. About 22%
of beliefs are no-edge, mostly from thin-sample downweighting.

Not built: the flow scout (its NSE sources are unverified, V6); the Redis hot copy of beliefs; live
use of the rate-limited publisher (the class exists and is tested); a belief panel on the old dev
page (the operations page shows beliefs).
