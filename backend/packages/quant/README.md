# stocksense_quant

StockSense quant core: scoring metrics, baselines, conformal calibration and point-in-time
features for the uncertainty layer (PHASE-03).

Location: `backend/packages/quant` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `auditor.py` | Auditor aggregations and drift detection (PHASE-03 §6.8). |
| `baselines.py` | Baseline forecasters (PHASE-03 §6.2). Every forecast the system issues is paired with these. |
| `calendar_math.py` | Trading-calendar-aware horizon maturity (PHASE-03 §6.7, risks table). |
| `conformal.py` | Conformal calibration of quantile forecasts (PHASE-03 §6.6, EOD split variant). |
| `evaluation.py` | Head-to-head walk-forward evaluation of the primary model against the baselines (PHASE-03 §6.10 and §9). Every model is scored on the same issue dates and th... |
| `features.py` | Point-in-time EOD features (PHASE-03 §6.1, feature set `eod_v1`). |
| `forecaster.py` | Issue and resolve end-of-day forecasts (PHASE-03 §6.7 and §6.8). |
| `metrics.py` | Forecast scoring metrics used by the Auditor (PHASE-03 §6.8, TRD §9.6). |
| `promotion.py` | Promotion gate (TRD §9.7): a candidate model replaces the production one only if, on the same evaluation window, its 80% coverage is within tolerance of nomi... |
| `quantile_gbm.py` | Primary return-distribution model: gradient-boosted quantile regression per horizon (PHASE-03 §6.5, TRD §7 "Primary: quantile gradient-boosting models per ho... |
| `regime.py` | Gaussian HMM regime model (PHASE-03 §6.4). |
| `scenarios.py` | Scenario labels and probabilities per ADR-0007. |
| `volatility.py` | GARCH(1,1) volatility forecasts (PHASE-03 §6.3, TRD: EOD GARCH via `arch`). |
| `walk_forward.py` | Walk-forward evaluation of the baselines over a closes series (PHASE-03 §6.10). |

## Tests

From `backend/`:

```bash
uv run pytest packages/quant/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
