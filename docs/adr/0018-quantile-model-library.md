# ADR 0018: Quantile model library

Status: proposed (records the code; accept to ratify)
Date: 2026-11-16

Context: Phase 03 left the choice between LightGBM and scikit-learn open. The code in
`packages/quant/.../quantile_gbm.py` uses scikit-learn's `HistGradientBoostingRegressor`, with no LightGBM
dependency.

Decision: **scikit-learn `HistGradientBoostingRegressor` (quantile loss), one model per quantile and horizon.**
It avoids a native dependency beyond what scikit-learn already needs and supports quantile loss.

Evidence: the head-to-head report (`backend/replay/reports/calibration-2026-10-06.md`) shows the champion by
mean CRPS is `ewma_normal` at horizons 1, 5 and 20; the quantile model is blocked by the promotion gate. The
library choice is therefore not the bottleneck. Switching to LightGBM is justified only if a controlled
comparison on the same features shows a CRPS gain.

Alternatives considered: LightGBM (faster, more tuning knobs; extra native dependency); statsmodels quantile
regression (linear only).

Consequences: The promotion gate keeps `ewma_normal` in production until a candidate beats it.
