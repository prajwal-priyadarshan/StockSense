# ADR 0008: Correlation discount form

Status: proposed — revisit after Phase 04 data, per `docs/README.md` phase overview
Date: 2026-09-22

**Implementation note (2026-11-16):** `packages/belief/.../engine.py` implements `1/sqrt(cluster size)`. The
empirical comparison against `1/n_c` has not been run. Keep as proposed until it is (REMAINING-WORK A-09).

Context: When multiple evidence items in the same cluster (e.g. five outlets repeating one wire
story) support the same conclusion, the belief engine must not treat them as five independent
confirmations (`ARCHITECTURE.md` §"belief update": `γ(c_i)` correlation discount).

Decision: Use **`1/√n_c`** (`n_c` = cluster size) as the v1 discount form. It reduces the combined
weight of a repeated story without collapsing it to the weight of a single item (`1/n_c` would),
which better matches the intuition that five independent-sounding outlets citing the same source
still carry a little more combined signal than one — but meaningfully less than five true
independent sources.

Alternatives considered:
- `1/n_c` — simpler, fully discounts to one effective source; more conservative but likely
  over-penalises clusters where outlets add small amounts of independent detail.

Consequences: Provisional. Once Phase 04 produces real evidence-cluster data, compare calibration
(coverage, Brier score) under both forms and accept whichever measurably calibrates better.

Verification notes: None external; decide empirically with Phase 04 data.
