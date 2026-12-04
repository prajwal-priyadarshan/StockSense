# Phase 03 — Uncertainty Core

| Field | Value |
|---------------|------------------------------------------------------------------------------|
| Depends on    | Phase 02 |
| Unlocks       | Phase 04 |
| Release       | R1 — Calibrated core |
| Status        | **Partially built.** The pure quant library exists and is tested; nothing is wired into services, and the prerequisite recorded sessions do not exist |
| Demo at end   | For each stock and horizon, a forecast range and regime probabilities; a calibration report from replay over historical data showing coverage and CRPS against baselines; the Auditor resolving forecasts automatically each day |

---

## 1. Goal

Turn market data into **calibrated** probabilistic forecasts, and build the machinery that scores
them. This phase produces the first numbers the product can be judged on, and the first honest
answer to "how good is this?".

## 2. Why this phase exists

Calibration is the product's central claim. A forecast that is not scored against outcomes is a
guess with decoration. Building the scoring loop *before* the belief layer means the belief layer
is judged from its first day against a baseline that already exists — and if beliefs turn out worse
than the pure models, the comparison is there to prove it.

The order also matters for honesty: baselines first, then models that must beat them. A model built
before its baseline tends to become its own benchmark.

## 3. Prerequisites

- [ ] Phase 02 acceptance criteria met; **at least five market sessions recorded**; daily history
      backfilled. *(Daily and minute history are backfilled. Zero sessions are recorded, and this
      is the binding constraint — see Phase 02 §9.)*
- [x] ADR-0007 (horizons and scenarios) accepted.
- [ ] ADR-0018 (quantile model library: LightGBM or scikit-learn) accepted.
- [ ] V12 (library APIs) and V13 (adaptive conformal method) checked.

## 4. Scope

**In scope:** the point-in-time feature store; baselines; volatility models; the regime model; return
distribution models; conformal calibration; forecast issuance and resolution; the Auditor; the
learning pipeline with a promotion gate; historical replay evaluation; the calibration API and page.

**Out of scope:** evidence, beliefs, reliability weights (Phase 04); LLMs (Phase 05).

Nothing in this phase is tenant-aware. Every artefact is class S — computed once, identical for
everyone. The only per-tenant aspect is who reads the calibration page.

## 5. Architecture slice

[`ARCHITECTURE-v1.md`](archive/ARCHITECTURE-v1.md) §4.7 (deterministic core), §7 (uncertainty model stack);
[`TRD.md`](TRD.md) §9 (model specifications).

## 6. Step-by-step instructions

### 6.1 Point-in-time feature store

1. Define the `eod_v1` feature set: returns over several windows, realized volatility, volume
   statistics, range measures, and index-relative features.
2. Compute features with `known_time` discipline: a feature for date `t` may use only data whose
   `known_time` is at or before `t`'s close. The test that matters is a **leakage test**: perturb a
   future bar and assert no feature at `t` changes.
3. Materialise into `market.features_1d` and `market.features_1m`, versioned by feature-set name so
   a model records which version it was trained on.

### 6.2 Baselines

Random walk from empirical return quantiles, and EWMA-normal. Both are always computed for every
horizon, and both appear in every report. A model that cannot beat them is not promoted.

### 6.3 Volatility models

EWMA with configurable λ, and GARCH(1,1) via `arch`. Horizon variance and normal quantiles.
Non-convergence raises rather than silently falling back, because a silent fallback makes a model
look better than it is.

### 6.4 Regime model

A Gaussian HMM on returns and volatility features, fit on a rolling window at EOD. States are
relabelled calm, trending or stressed by ascending volatility so labels stay stable across refits.
An online forward filter uses only past bars and is checked against the library's posterior on the
same prefix.

### 6.5 Return distribution models

Quantile models per horizon producing q05 to q95 from point-in-time features (ADR-0018).
Scenario-conditional components are derived by conditioning quantile outputs on the scenario bands
from ADR-0007.

### 6.6 Conformal calibration

Split conformal on a rolling calibration window per horizon and regime; adaptive conformal updates
for the intraday nowcast (V13). The conformity scores and the finite-sample adjustment are
implemented from the definitions rather than taken on trust from a tutorial, because the v1 APIs of
the available libraries differ from older examples.

### 6.7 Forecast issuance

1. At EOD, issue `forecast.issued` per (symbol, horizon) with scenario probabilities, quantiles and
   the baseline quantiles alongside.
2. Persist to `ledger.forecasts` with `issue_known_time` and `maturity_time` computed on the trading
   calendar, so a 5-day horizon skips weekends and holidays.
3. Forecasts are immutable. A changed model issues new forecasts; it never revises old ones.

### 6.8 Auditor

1. At maturity, compute the realised return bitemporally and resolve the forecast: Brier, log score,
   CRPS, interval coverage at 50, 80 and 90, and width.
2. Emit `forecast.resolved`; persist to `ledger.forecast_resolutions`.
3. Aggregate into rolling calibration reports by horizon, regime and model version.
4. Detect drift: a sustained coverage breach or a CRPS regression triggers a retraining job.

### 6.9 Learning pipeline

Dagster jobs for feature backfill, prior fitting, model training, walk-forward reporting and
candidate evaluation. MLflow holds the registry with `production` and `candidate` aliases. The
promotion gate from [`TRD.md`](TRD.md) §9.7 is code, not judgement, and promotion is a logged action.

### 6.10 Historical replay evaluation

Run walk-forward evaluation over the available daily history and produce the first calibration
report. State the window and the sample size on every figure; where the sample is too small, say so
rather than reporting a number.

### 6.11 API and page

`GET /v1/calibration` with scope filters, and the stock page's forecast range and regime. The
frontend work is the Calibration page from [`UI-SPEC.md`](UI-SPEC.md) §6.7, which must render
`n too small` honestly.

## 7. File structure added in this phase

See [`FOLDER-STRUCTURE.md`](FOLDER-STRUCTURE.md) §2, §3 and §5. This phase adds to
`packages/quant` (built), creates `services/quant_core`, `services/auditor`, the `pipelines/` jobs
and schedules, migrations for `ledger.forecasts`, `ledger.forecast_resolutions` and
`ledger.priors`, and `frontend/src/pages/Calibration.tsx`.

## 8. Deliverables

1. Point-in-time feature store with a passing leakage test.
2. Baselines, volatility, regime, distribution and conformal layers.
3. Forecast issuance and automated resolution.
4. The Auditor with calibration reports and drift detection.
5. The learning pipeline with an enforced promotion gate.
6. The first walk-forward report on real history.
7. The calibration API and page.

## 9. Acceptance criteria

None are met yet. The prerequisite of five recorded sessions is unsatisfied, so the intraday parts
cannot even begin; the daily parts are blocked only on wiring.

- [ ] Leakage tests pass: future data cannot influence features at `t`.
- [ ] A walk-forward report exists for at least one year of daily history **[TARGET]**.
- [ ] 80% intervals achieve coverage within tolerance (75–85%) on walk-forward evaluation for at least one horizon.
- [ ] The primary model's CRPS is no worse than the best baseline's for at least one horizon, or the report explains why not.
- [ ] Forecasts are issued and resolved automatically on consecutive trading days.
- [ ] Regime probabilities update live during market hours.
- [ ] The promotion gate blocks a deliberately worse candidate model.
- [ ] Replaying the same period twice yields identical forecasts.
- [ ] The calibration page shows coverage, CRPS and Brier against baselines with sample sizes, and reports small samples honestly.

## 10. Tests

Unit tests for every metric against hand-computed values; property tests for monotonic quantiles and
for the leakage invariant; a determinism test over a replayed period; a promotion-gate test with a
deliberately degraded candidate; a trading-calendar test for maturity dates across weekends and
holidays.

## 11. Metrics to record

Coverage at 50, 80 and 90 by horizon and regime; CRPS and Brier against baselines; ECE; interval
width; the number of forecasts issued and resolved; model training time; walk-forward run time.

## 12. Risks and pitfalls

| Pitfall | Avoidance |
|---------------------------------------------------|---------------------------------------------------------------------------|
| Look-ahead leaking through a feature | `known_time` discipline plus the perturbation test |
| Overfitting to a short history | Walk-forward only; baselines always reported; sample sizes always shown |
| A silent fallback making a model look good | Non-convergence raises; fallbacks are logged and reported |
| Calibrating on the training window | Separate conformal calibration window, never the training set |
| Maturity dates computed on calendar days | Trading-calendar arithmetic with the transcribed holiday list |
| Reporting a metric without its sample size | Every figure carries `n`; small samples say so |
| Promoting a model by judgement | The gate is code; promotion is logged |
| Unmaintained library surprises | V12; `hmmlearn` and the scoring library are pinned with a documented escape hatch |

## 13. Items to verify in this phase

V12 (`arch`, `hmmlearn` and scoring-library APIs), V13 (adaptive conformal method details), and
ADR-0018's library choice measured on real data rather than assumed.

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

### 14.2 Progress (2026-10-06): primary model evaluated, promotion gate built

Walk-forward on real data: 50 NSE large caps, daily closes 2025-09-28 to 2026-10-04 (251 bars
each). Same issue dates for every model (t from 100 to the last index with an outcome). Raw bars,
no corporate-action adjustment: a check found no daily move above 25%, so no obvious split
artefacts. Overlapping horizons and a shared market factor mean the effective sample is much
smaller than n, so coverage differences of a few points are not significant.

| horizon | model | n | cov 50 | cov 80 | cov 90 | mean CRPS |
|---|---|---|---|---|---|---|
| 1d | random walk | 7500 | 0.452 | 0.751 | 0.859 | 0.00776 |
| 1d | EWMA-normal | 7500 | 0.558 | 0.817 | 0.893 | **0.00764** |
| 1d | GARCH(1,1) | 7500 | 0.570 | 0.822 | 0.895 | 0.00770 |
| 1d | GBM quantile (primary) | 7500 | 0.489 | 0.781 | 0.876 | 0.00778 |
| 5d | random walk | 7300 | 0.452 | 0.754 | 0.858 | 0.01722 |
| 5d | EWMA-normal | 7300 | 0.543 | 0.819 | 0.898 | **0.01658** |
| 5d | GARCH(1,1) | 7300 | 0.558 | 0.827 | 0.906 | 0.01672 |
| 5d | GBM quantile (primary) | 7300 | 0.473 | 0.768 | 0.870 | 0.01708 |
| 20d | random walk | 6550 | 0.448 | 0.735 | 0.822 | 0.03679 |
| 20d | EWMA-normal | 6550 | 0.528 | 0.825 | 0.912 | **0.03302** |
| 20d | GARCH(1,1) | 6550 | 0.549 | 0.845 | 0.926 | 0.03321 |
| 20d | GBM quantile (primary) | 6550 | 0.470 | 0.771 | 0.857 | 0.03590 |

Findings:
- The primary GBM quantile model does **not** beat the best baseline on CRPS at any horizon, so
  per PHASE-03 §9 the baselines stay in production. The promotion gate (below) enforces this.
- Coverage at the 80% level is within the 75-85% tolerance for EWMA-normal and GARCH at every
  horizon, and for GBM. Random walk falls below 75% at 20 days.
- Runtime: the GBM walk-forward takes about 24-54 minutes per horizon, because training rows are
  rebuilt from scratch on each refit. This needs fixing before it can run daily.

Built: `quantile_gbm.py` (panel gradient-boosted quantile models, non-crossing, leakage-safe
refits; scikit-learn 1.9.1 pinned; no dedicated unit tests yet), `promotion.py` (TRD §9.7 gate:
coverage tolerance, CRPS no worse than champion, no regime breaching tolerance; ECE not yet checked),
with 5 tests in `test_promotion.py`. Full suite: 472 passing.

**Not built yet:** forecast ledger migrations and the issue/resolve job, Auditor service and drift
detection, `/v1/calibration`, Grafana calibration dashboard, MLflow and Dagster (ADR-0002 pins
them; not installed, so models are versioned in code for now), regime live filtering in the stream
engine, and scenario-conditional components. Acceptance items that need live forecasts (issued and
resolved on consecutive trading days, regime probabilities updating during market hours) are
blocked on calendar time.

## 15. Handoff to Phase 04

Phase 04 needs: scenario-conditional distribution components, regime probabilities (EOD + live),
forecast lifecycle, Auditor aggregation hooks (to extend with per-source reliability), and
`model.output` records to wrap as quant evidence.

## 16. Status update (2026-10-07)

Built and run on the stored daily bars (50 symbols, Sep 2025 to Oct 2026):

- Head-to-head calibration report: `replay/reports/calibration-2026-10-06.md`. The quantile GBM has
  a higher mean CRPS than EWMA-normal at horizons 1, 5 and 20, and the promotion gate keeps EWMA-normal.
- Forecast lifecycle: issue, resolve and the Auditor (`services/auditor`, `backend/scripts/run_eod`).
  Walk-forward backfill over Oct 2025 to Oct 2026 resolved 27,350 forecasts. 80% coverage is 0.78 to
  0.81 across horizons. No drift.
- Calendar: the bundled NSE holiday list was incomplete (two entries). It now covers 2025 and 2026.
  Entries from aggregators are marked "secondary" until checked against NSE's circular.
- `/v1/calibration` and forecast price bands on `/v1/stocks/{symbol}`.

Not built or not met: the online HMM regime filter in the stream engine (needs live ticks); the
5-session recording prerequisite (calendar-gated).

### 2026-10-13 update

Built:

- MLflow experiment tracking for the walk-forward calibration report. `backend/scripts/run_calibration`
  logs one run per (model, horizon) to a local file store (`replay/mlruns`, no server) under the
  `stocksense-calibration` experiment, tagged with primary/champion/promoted. Uses `mlflow-skinny`,
  not full `mlflow` - `mlflow`'s `pyarrow` dependency has no prebuilt wheel for this Python yet and
  fails building from source (missing Arrow C++/cmake). The production model selection is still
  only `replay/models/production.json`; MLflow is additional history, not a second gate. Verified
  with `uv run --package stocksense_replay pytest replay/tests/test_tracking.py` (a real local file
  store, not mocked) and `uv sync --all-packages`.
- A Grafana calibration dashboard (`infra/grafana/dashboards/calibration.json`): coverage 50/80/90,
  mean CRPS, mean Brier, resolved-forecast count, by model and horizon. Backed by new
  `stocksense_calibration_*` Prometheus gauges, set on every `GET /v1/calibration` call (a new
  `gauge()` helper lands in `stocksense_observability` next to `counter()`/`histogram()`). The
  gauges only move when that endpoint is actually called (dashboard view or a poller) - noted on
  the dashboard itself, since the gateway has no scheduled scrape of its own yet (it isn't in
  `infra/compose/docker-compose.infra.yml`, same as the other application services per
  `infra/prometheus/prometheus.yml`'s existing comments).

Not built, with reasons: Dagster. Skipped - Temporal already orchestrates the EOD/calibration
cycle end to end (`backend/scripts/run_eod`, the Temporal schedule from Phase 06), so a second
asset-based orchestrator would duplicate that role rather than fill a gap, for a cost (a new
service, a new scheduler daemon, a new dependency surface) that is hard to justify without a
concrete asset-lineage need this project actually has. Revisit if a real multi-stage data-asset
pipeline (e.g. feature materialization with lineage tracking) shows up that Temporal genuinely
doesn't fit.
