# ADR 0007: Horizons and scenarios

Status: proposed
Date: 2026-09-22

Context: `PRD.md` §"Open questions" proposes horizons and a scenario set; `TRD.md` §"quant models"
defines scenarios as thresholds on forward return relative to volatility (`k·σ_h`). This needs to
be fixed so every downstream phase (uncertainty core, belief layer, agents) uses the same
definitions.

Decision:
- **Horizons**: intraday nowcast, 1 trading day, 5 trading days, 20 trading days.
- **Scenarios** per horizon: `rerate` (forward return `> +k·σ_h`), `range` (`-k·σ_h ≤ return ≤
  +k·σ_h`), `derate` (`< -k·σ_h`), where `σ_h` is the horizon's volatility-scaled band.
- **k = 1.0** as the v1 starting threshold (one standard deviation), applied uniformly across
  horizons initially.

Alternatives considered:
- Horizon-specific `k` values — deferred: needs calibration data from replay (Phase 03) to tune
  sensibly; starting uniform avoids guessing per-horizon numbers with no data yet.
- More than three scenarios (e.g. splitting `derate` by severity) — rejected for v1: adds
  complexity before the three-scenario model is proven out.

Consequences: `k=1.0` is provisional — Phase 03's calibration report (coverage, Brier/CRPS) is
the trigger to revisit this ADR and tune `k` per horizon/regime.

Verification notes: None external; revisit with Phase 03 calibration data.
