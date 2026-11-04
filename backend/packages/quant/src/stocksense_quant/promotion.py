"""Promotion gate (TRD §9.7): a candidate model replaces the production one only if, on the same
evaluation window, its 80% coverage is within tolerance of nominal, its mean CRPS is no worse, and
no regime breaches the coverage tolerance.

ECE of scenario probabilities is not checked yet: the walk-forward does not emit scenario
probabilities, so the gate cannot compute it. Add it when that output exists.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

NOMINAL_COVERAGE_80 = 0.80
COVERAGE_TOLERANCE = 0.05  # PHASE-03 §9: 80% intervals should land in 75-85%


@dataclass(frozen=True)
class ModelEvaluation:
    model: str
    horizon: int
    coverage_80: float
    mean_crps: float
    coverage_80_by_regime: Mapping[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class PromotionDecision:
    promote: bool
    reasons: tuple[str, ...]


def decide_promotion(
    candidate: ModelEvaluation,
    champion: ModelEvaluation,
    *,
    nominal: float = NOMINAL_COVERAGE_80,
    tolerance: float = COVERAGE_TOLERANCE,
) -> PromotionDecision:
    if candidate.horizon != champion.horizon:
        raise ValueError("candidate and champion must be evaluated on the same horizon")
    reasons: list[str] = []
    if abs(candidate.coverage_80 - nominal) > tolerance:
        reasons.append(
            f"coverage {candidate.coverage_80:.3f} outside {nominal:.2f} +/- {tolerance:.2f}"
        )
    for regime, coverage in sorted(candidate.coverage_80_by_regime.items()):
        if abs(coverage - nominal) > tolerance:
            reasons.append(f"regime {regime} coverage {coverage:.3f} breaches tolerance")
    if candidate.mean_crps > champion.mean_crps:
        reasons.append(
            f"CRPS {candidate.mean_crps:.6f} worse than champion {champion.mean_crps:.6f}"
        )
    return PromotionDecision(promote=not reasons, reasons=tuple(reasons))
