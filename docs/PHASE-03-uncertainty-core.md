# Phase 03 — Uncertainty Core

| Field | Value |
|---|---|
| Depends on | Phase 02 |
| Unlocks | Phase 04 |
| Release | R1 — Calibrated core |
| Demo at end | For each stock and horizon, StockSense shows a forecast range and regime probabilities; a calibration report (from replay over historical data) shows coverage and CRPS vs baselines; the Auditor resolves forecasts automatically every day |

---

## 1. Goal

Build the deterministic uncertainty engine: volatility, regime, return distributions and conformal
calibration — plus the Auditor that scores forecasts. This phase proves StockSense can state
calibrated ranges *before* any agent or belief logic exists.

## 2. Why this phase exists

The whole product promise ("how sure it is") rests on calibration. If the base models are not
calibrated, no amount of evidence fusion will fix it. Building the Auditor now means every later
component is measured from day one.

## 3. Prerequisites

- [ ] Phase 02 acceptance criteria met; ≥ 5 sessions recorded; daily history backfilled.
- [ ] ADR 0007 (horizons, scenarios) accepted.
- [ ] V12, V13 checked (library APIs, adaptive conformal method).

## 4. Scope

**In scope**
- Point-in-time feature store on TimescaleDB (EOD + intraday features).
- Baseline models: random walk (empirical), EWMA-normal.
- Volatility models: EWMA, GARCH-family (EOD); intraday realized vol with seasonality.
- Regime: Gaussian HMM (EOD fit) + online filtering in the stream engine.
- Quantile models per horizon.
- Conformal layer: split (EOD) + adaptive (intraday).
- Scenario labelling (rerate/range/derate) and scenario-conditional components.
- `forecast.issued` / `forecast.resolved`; Auditor scoring and calibration reports.
- MLflow registry; Dagster training/evaluation jobs; promotion gate.
- `EodWorkflow` v0 (plain scheduled job for now; moved to Temporal in Phase 06).
- API: forecasts on stock page, `/v1/calibration`.

**Out of scope**
- Evidence, beliefs, reliability weights for sources (Phase 04), agents.

## 5. Architecture slice

Quant core (§4.7), Auditor (§4.7), learning pipeline (§4.9), uncertainty model stack (§7), stream
engine regime filtering (§4.5), flow 5.7 (partial).

## 6. Step-by-step instructions

### 6.1 Point-in-time feature store
1. Define feature sets: `eod_v1` (returns over windows, realized vol, EWMA vol, GARCH vol, volume
   features, gap stats, index-relative returns) and `intraday_v1` (from Phase 02 streaming features).
2. Store in `market.features_1d` / `features_1m` with `valid_time`, `known_time`, `feature_set_version`.
3. Training-set builder that joins features and labels **as of** issue time only; forward-return
   labels computed strictly from future bars and attached only for training/evaluation.
4. Leakage tests: shuffling future bars must not change features at time t.

### 6.2 Baselines
1. Random walk empirical quantiles from rolling historical returns per horizon.
2. EWMA-normal: σ from EWMA; quantiles from normal (and a Student-t variant).
3. Baselines always produced for every forecast (`baseline_quantiles`).

### 6.3 Volatility models
1. EWMA with configurable λ; GARCH(1,1) (and one asymmetric variant) fit on rolling windows (V12).
2. Intraday realized vol with time-of-day seasonal profile; ratio of current to profile as a
   feature.
3. Store model outputs as `model.output` records (versioned).

### 6.4 Regime model
1. Gaussian HMM with 2–4 states on (return, vol) features for index and stocks (or index-driven
   regime applied to stocks — record choice).
2. Label mapping: states → calm/trending/stressed by emission means/variances; mapping stored with
   model version so labels are stable across refits.
3. Stream engine: online forward filtering each minute bar using current EOD-fitted parameters;
   `regime_probs` in Redis `live:{symbol}` and index key.

### 6.5 Return distribution models
1. Per horizon (1d, 5d, 20d), gradient-boosted quantile models for q05, q10, q25, q50, q75, q90, q95
   on `eod_v1` features (+ regime probs).
2. Enforce non-crossing quantiles (sort or monotone post-processing).
3. Intraday nowcast (to close): scale historical intraday return distribution by live vol ratio.
4. Scenario definitions: thresholds `±k·σ_h`; compute scenario probabilities from the predictive
   distribution; scenario-conditional components (truncated distributions) stored for Phase 04.

### 6.6 Conformal calibration
1. EOD: split conformal on a rolling calibration window per (horizon, regime) to adjust interval
   endpoints to nominal coverage.
2. Intraday: adaptive conformal update of the miscoverage target based on recent hits/misses
   (V13).
3. Record conformal parameters with each forecast.

### 6.7 Forecast issuance
1. Cadence: EOD after close for 1d/5d/20d; intraday nowcast every N minutes.
2. `forecast.issued` with `issue_known_time`, `maturity_time` (trading-calendar aware),
   quantiles, scenario probs, baseline quantiles, model versions.
3. Persist to `ledger.forecasts`.

### 6.8 Auditor
1. Resolution job: at maturity (Clock + calendar), compute realised return from bars known at
   maturity; emit `forecast.resolved` with all metrics (TRD §9.6).
2. Aggregations: rolling 20/60/250-day windows by horizon, regime, model version; reliability
   curves; PIT histograms.
3. Drift detection: coverage outside tolerance for K consecutive windows → `drift.detected`.
4. Calibration report generator (Markdown/HTML artifact stored in object store + API).

### 6.9 Learning pipeline
1. MLflow: experiments per model family; registry aliases `production`, `candidate`.
2. Dagster jobs: `build_training_set`, `train_vol`, `train_regime`, `train_quantiles`,
   `evaluate_on_replay`, `promote_if_better`.
3. Promotion gate (TRD §9.7) implemented as code; promotion emits `config.changed`
   (model alias change) so replays know which model was active when.

### 6.10 Historical replay evaluation
1. Walk-forward: train on window, issue forecasts over the next period as if live (using
   historical `known_time`), slide. Use the replay harness where possible so the exact production
   code issues forecasts.
2. Produce the first calibration report comparing primary models vs baselines.

### 6.11 API and dev page
- `/v1/stocks/{symbol}` adds forecast ranges per horizon and regime probabilities.
- `/v1/calibration` returns aggregated metrics.
- Dev page shows ranges and a simple calibration table.

## 7. File structure added in this phase

```
services/
├── quant_core/
│   ├── main.py
│   ├── feature_store/
│   │   ├── definitions.py          # eod_v1, intraday_v1
│   │   ├── builder.py              # point-in-time joins
│   │   └── labels.py               # forward returns, scenario labels
│   ├── models/
│   │   ├── baselines.py
│   │   ├── volatility.py
│   │   ├── regime.py
│   │   ├── quantiles.py
│   │   ├── nowcast.py
│   │   ├── scenarios.py
│   │   └── conformal.py
│   ├── registry.py                 # MLflow loading by alias
│   ├── forecaster.py               # issues forecast.issued
│   └── Dockerfile
├── auditor/
│   ├── main.py
│   ├── resolver.py
│   ├── metrics.py                  # brier, log score, crps, coverage, width, ece, pit
│   ├── aggregations.py
│   ├── drift.py
│   ├── reports.py
│   └── Dockerfile
└── stream_engine/
    └── regime_filter.py            # online HMM forward filtering
pipelines/
├── definitions.py                  # Dagster repository
├── jobs/
│   ├── build_training_set.py
│   ├── train_volatility.py
│   ├── train_regime.py
│   ├── train_quantiles.py
│   ├── evaluate_on_replay.py
│   └── promote.py
└── resources.py
packages/
├── schemas/src/stocksense_schemas/   forecast_events.py, model_events.py, drift_events.py
└── domain/src/stocksense_domain/     forecast.py, distribution.py, scenario.py, calendar_math.py
infra/
├── compose/docker-compose.ml.yml    # mlflow, dagster
├── migrations/
│   ├── 0010_features.sql
│   ├── 0011_forecasts_and_resolutions.sql
│   └── 0012_model_outputs.sql
└── grafana/dashboards/calibration.json
tests/
├── unit/        metrics vs hand-computed values, quantile non-crossing, scenario thresholds
├── property/    no feature uses data with known_time > as_of; coverage math invariants
├── integration/ forecast issue → resolve lifecycle
└── replay/      walk-forward determinism; calibration regression test
```

## 8. Deliverables

1. Point-in-time feature store with leakage tests.
2. Baselines, volatility, regime, quantile, nowcast and conformal models in the registry.
3. Forecast lifecycle (issue → resolve) running daily.
4. Auditor with metrics, aggregations, drift detection and reports.
5. First walk-forward calibration report.
6. Calibration Grafana dashboard + API.

## 9. Acceptance criteria

- [ ] Leakage tests pass (future data cannot influence features at t).
- [ ] Walk-forward report exists for ≥ 1 year of daily history **[TARGET]** (use what history
      limits allow; record actual).
- [ ] 80% intervals achieve coverage within tolerance (e.g. 75–85%) on walk-forward evaluation for
      each horizon **[TARGET]**; record actual per regime.
- [ ] Primary model CRPS ≤ best baseline CRPS for at least one horizon, or the report explains
      why baselines remain in production.
- [ ] Forecasts are issued and resolved automatically on consecutive trading days.
- [ ] Regime probabilities update live during market hours.
- [ ] Promotion gate blocks a deliberately worse candidate model.
- [ ] Replaying the same period twice yields identical forecasts.

## 10. Tests

- Unit: every metric against hand-worked examples; conformal adjustment on synthetic data with
  known distribution; calendar-aware maturity (holidays, weekends).
- Property: quantiles non-crossing; probabilities in [0,1] and scenario probs sum to 1.
- Integration: EOD job end-to-end on a fixed dataset.
- Replay: walk-forward determinism; calibration regression (coverage must not drop by more than ε
  vs committed baseline report).

## 11. Metrics to record

Coverage (50/80/90) and width per horizon and regime; CRPS vs baselines; ECE of scenario probs;
time to run EOD job; training times.

## 12. Risks and pitfalls

| Pitfall | Avoidance |
|---|---|
| Overfitting quantile models | Walk-forward only; simple features first; compare to baselines |
| Regime label flipping between refits | Stable state-to-label mapping by emission stats |
| Survivorship bias in universe | Universe membership stored bitemporally; use historical constituents where available |
| Calendar mistakes in maturity | Trading-calendar-aware horizon math with tests |
| Treating good backtest as good live | Keep auditing live forecasts separately from replay results |

## 13. Items to verify in this phase

V12 (library APIs), V13 (adaptive conformal method).

## 14. Outcome log

| Item | Result |
|---|---|
| Coverage 80% by horizon | |
| CRPS vs baseline | |
| Regime model choice | |
| Models promoted | |
| Date completed | |

### 14.1 Progress (2026-10-05): pure quant core built and tested

Built `packages/quant` (`stocksense_quant`):
- `metrics.py`: pinball loss, CRPS from quantiles, interval hits, coverage, Brier, binned ECE,
  and `score_forecast` for the Auditor.
- `baselines.py`: empirical quantiles, random-walk (overlapping h-day sums), EWMA variance and
  EWMA-normal forecasts.
- `volatility.py`: GARCH(1,1) via `arch` 8.0.0 (pinned per ADR-0002), with horizon variance and
  normal quantiles. It raises on non-convergence instead of silently falling back.
- `regime.py`: Gaussian HMM via `hmmlearn` 0.3.3 (pinned per ADR-0002). States are relabelled
  calm/trending/stressed by ascending volatility, so labels are stable. Online forward filter that
  uses only past bars, checked against hmmlearn's posterior on the same prefix.
- `conformal.py`: CQR conformity scores and finite-sample split-conformal adjustment.
- `features.py`: point-in-time `eod_v1` features with a Hypothesis leakage test.
- `scenarios.py`: ADR-0007 labels and probabilities (normal and empirical).
- `calendar_math.py`: trading-day maturity that skips weekends and holidays.
- `walk_forward.py`: walk-forward harness with random-walk, EWMA-normal and GARCH forecasters.

Tests: 56 in `packages/quant/tests`. Full `make lint`, `make typecheck` and `make test` pass.
Config changes made for this: mypy target bumped from 3.11 to 3.12, because NumPy 2.5's stubs
use 3.12 syntax; and `arch`, `hmmlearn`, `scipy` added to the missing-stubs override list.
One known warning: hmmlearn's internals emit a NumPy 2.5 deprecation warning during tests.

**Not yet built:** gradient-boosted quantile models (needs a dependency decision: LightGBM or
scikit-learn), MLflow registry, Dagster jobs, `forecast.issued` / `forecast.resolved` events,
`ledger.forecasts` migrations, the Auditor service and drift detection, `/v1/calibration`,
and the first walk-forward report on real data.

**Acceptance status:** none of the §9 criteria is met yet. The prerequisite "at least 5 sessions
recorded and daily history backfilled" is blocked on the Phase 02 broker-login issue (see
PHASE-02 §14.3).

## 15. Handoff to Phase 04

Phase 04 needs: scenario-conditional distribution components, regime probabilities (EOD + live),
forecast lifecycle, Auditor aggregation hooks (to extend with per-source reliability), and
`model.output` records to wrap as quant evidence.

## 16. Status update (2026-10-07)

Built and run on the stored daily bars (50 symbols, Sep 2025 to Oct 2026):

- Head-to-head calibration report: `replay/reports/calibration-2026-10-06.md`. The quantile GBM has
  a higher mean CRPS than EWMA-normal at horizons 1, 5 and 20, and the promotion gate keeps EWMA-normal.
- Forecast lifecycle: issue, resolve and the Auditor (`services/auditor`, `infra/scripts/run_eod`).
  Walk-forward backfill over Oct 2025 to Oct 2026 resolved 27,350 forecasts. 80% coverage is 0.78 to
  0.81 across horizons. No drift.
- Calendar: the bundled NSE holiday list was incomplete (two entries). It now covers 2025 and 2026.
  Entries from aggregators are marked "secondary" until checked against NSE's circular.
- `/v1/calibration` and forecast price bands on `/v1/stocks/{symbol}`.

Not built or not met: the online HMM regime filter in the stream engine (needs live ticks);
MLflow and Dagster (the production model is a JSON file, `replay/models/production.json`); the
Grafana calibration dashboard; the 5-session recording prerequisite (calendar-gated).
