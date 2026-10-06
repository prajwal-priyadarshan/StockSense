"""Auditor aggregations and drift detection (PHASE-03 §6.8).

Pure functions over resolved forecasts. The database and event wiring live in the EOD job, so
these rules can be tested on fixed data without a running stack.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from stocksense_quant.metrics import empirical_coverage

NOMINAL = {"50": 0.50, "80": 0.80, "90": 0.90}
COVERAGE_TOLERANCE = 0.05  # PHASE-03 §9: 80% intervals should land in 75-85%
DRIFT_WINDOW = 60  # sessions per window
DRIFT_CONSECUTIVE = 3  # windows that must all breach before drift is raised


@dataclass(frozen=True)
class ResolvedRecord:
    """The fields the Auditor needs from one resolved forecast."""

    model: str
    horizon: int
    maturity_date: date
    hits: Mapping[str, bool]
    crps: float
    brier: float
    width_80: float


@dataclass(frozen=True)
class GroupSummary:
    model: str
    horizon: int
    n: int
    coverage: Mapping[str, float]
    mean_crps: float
    mean_brier: float
    mean_width_80: float


@dataclass(frozen=True)
class DriftSignal:
    model: str
    horizon: int
    level: str
    coverage: float
    windows: int
    as_of: date


def summarise(records: Sequence[ResolvedRecord]) -> GroupSummary:
    if not records:
        raise ValueError("cannot summarise zero records")
    n = len(records)
    return GroupSummary(
        model=records[0].model,
        horizon=records[0].horizon,
        n=n,
        coverage={label: empirical_coverage([r.hits[label] for r in records]) for label in NOMINAL},
        mean_crps=sum(r.crps for r in records) / n,
        mean_brier=sum(r.brier for r in records) / n,
        mean_width_80=sum(r.width_80 for r in records) / n,
    )


def group_by_model_and_horizon(
    records: Sequence[ResolvedRecord],
) -> dict[tuple[str, int], list[ResolvedRecord]]:
    groups: dict[tuple[str, int], list[ResolvedRecord]] = {}
    for record in records:
        groups.setdefault((record.model, record.horizon), []).append(record)
    for members in groups.values():
        members.sort(key=lambda r: r.maturity_date)
    return groups


def rolling_summaries(
    records: Sequence[ResolvedRecord], windows: Sequence[int] = (20, 60, 250)
) -> dict[tuple[str, int, int], GroupSummary]:
    """Summary of the most recent `w` resolved forecasts for each (model, horizon, w)."""
    out: dict[tuple[str, int, int], GroupSummary] = {}
    for (model, horizon), members in group_by_model_and_horizon(records).items():
        for w in windows:
            out[(model, horizon, w)] = summarise(members[-w:])
    return out


def detect_coverage_drift(
    records: Sequence[ResolvedRecord],
    *,
    label: str = "80",
    window: int = DRIFT_WINDOW,
    consecutive: int = DRIFT_CONSECUTIVE,
    tolerance: float = COVERAGE_TOLERANCE,
) -> list[DriftSignal]:
    """Raise a signal for each (model, horizon) whose most recent `consecutive` windows of
    `window` resolved forecasts all have coverage outside nominal +/- tolerance."""
    nominal = NOMINAL[label]
    signals: list[DriftSignal] = []
    for (model, horizon), members in group_by_model_and_horizon(records).items():
        if len(members) < window * consecutive:
            continue
        latest = [
            members[len(members) - (i + 1) * window : len(members) - i * window]
            for i in range(consecutive)
        ]
        coverages = [empirical_coverage([r.hits[label] for r in chunk]) for chunk in latest]
        if all(abs(c - nominal) > tolerance for c in coverages):
            signals.append(
                DriftSignal(
                    model=model,
                    horizon=horizon,
                    level=label,
                    coverage=coverages[0],
                    windows=consecutive,
                    as_of=members[-1].maturity_date,
                )
            )
    return signals
