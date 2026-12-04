"""Auditor aggregations and drift detection (PHASE-03 §6.8).

Pure functions over resolved forecasts. The database and event wiring live in the EOD job, so
these rules can be tested on fixed data without a running stack.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from stocksense_quant.metrics import empirical_coverage

NOMINAL = {"50": 0.50, "80": 0.80, "90": 0.90}
COVERAGE_TOLERANCE = 0.05  # PHASE-03 §9: 80% intervals should land in 75-85%
DRIFT_WINDOW = 60  # trading sessions per window
DRIFT_CONSECUTIVE = 3  # windows that must all breach before drift is raised
ALL_HISTORY = 10**9  # a window larger than any history: the whole resolved ledger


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
    symbol: str = ""  # needed only to pair two models' forecasts of the same thing


@dataclass(frozen=True)
class PairedSummary:
    """One model against another on exactly the same forecasts. `difference` is model Brier minus
    baseline Brier, so negative means the model did better."""

    model: str
    baseline: str
    horizon: int
    window: int
    n: int
    sessions: int
    model_brier: float
    baseline_brier: float
    sessions_better: int  # maturity sessions on which the model's mean Brier was the lower one

    @property
    def difference(self) -> float:
        return self.model_brier - self.baseline_brier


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


def _last_sessions(members: Sequence[ResolvedRecord], sessions: int) -> list[ResolvedRecord]:
    """Records whose maturity falls within the most recent `sessions` distinct maturity dates.
    Counting sessions, not forecasts: every session resolves one forecast per symbol, so a count
    of forecasts would span only a fraction of a day."""
    dates = sorted({r.maturity_date for r in members})
    keep = set(dates[-sessions:])
    return [r for r in members if r.maturity_date in keep]


def paired_summaries(
    records: Sequence[ResolvedRecord], model: str, windows: Sequence[int]
) -> list[PairedSummary]:
    """`model` against every other model, per horizon and window, counting only the forecasts both
    made for the same symbol and maturity. Models that started on different dates cover different
    market periods, so their own-history averages must not be compared with each other (B10)."""
    by_group: dict[tuple[str, int], dict[tuple[str, date], ResolvedRecord]] = {}
    for record in records:
        key = (record.symbol, record.maturity_date)
        by_group.setdefault((record.model, record.horizon), {})[key] = record

    out: list[PairedSummary] = []
    for (name, horizon), others in sorted(by_group.items()):
        mine = by_group.get((model, horizon))
        if name == model or mine is None:
            continue
        shared = sorted(set(mine) & set(others), key=lambda k: (k[1], k[0]))
        if not shared:
            continue
        dates = sorted({day for _, day in shared})
        for window in windows:
            keep = set(dates[-window:])
            keys = [k for k in shared if k[1] in keep]
            daily: dict[date, float] = {}
            for key in keys:
                daily[key[1]] = daily.get(key[1], 0.0) + mine[key].brier - others[key].brier
            out.append(
                PairedSummary(
                    model=model,
                    baseline=name,
                    horizon=horizon,
                    window=window,
                    n=len(keys),
                    sessions=len(daily),
                    model_brier=sum(mine[k].brier for k in keys) / len(keys),
                    baseline_brier=sum(others[k].brier for k in keys) / len(keys),
                    sessions_better=sum(1 for total in daily.values() if total < 0),
                )
            )
    return out


def rolling_summaries(
    records: Sequence[ResolvedRecord], windows: Sequence[int] = (20, 60, 250)
) -> dict[tuple[str, int, int], GroupSummary]:
    """Summary over the most recent `w` trading sessions for each (model, horizon, w)."""
    out: dict[tuple[str, int, int], GroupSummary] = {}
    for (model, horizon), members in group_by_model_and_horizon(records).items():
        for w in windows:
            out[(model, horizon, w)] = summarise(_last_sessions(members, w))
    return out


BINS = 10


@dataclass(frozen=True)
class ReliabilityBin:
    """Forecasts that gave a scenario a probability in [lower, lower + 0.1): what they said on
    average, and how often the scenario then happened."""

    horizon: int
    scenario: str
    lower: float
    n: int
    predicted: float
    observed: float


def reliability_bins(
    outcomes: Iterable[tuple[int, Mapping[str, float], str]],
) -> list[ReliabilityBin]:
    """`outcomes` is (horizon, scenario probabilities, realised scenario) per resolved forecast."""
    found: dict[tuple[int, str, int], list[tuple[float, bool]]] = {}
    for horizon, probs, realised in outcomes:
        for scenario, p in probs.items():
            index = min(int(p * BINS), BINS - 1)
            found.setdefault((horizon, scenario, index), []).append((p, scenario == realised))
    return [
        ReliabilityBin(
            horizon,
            scenario,
            index / BINS,
            len(cases),
            sum(p for p, _ in cases) / len(cases),
            sum(hit for _, hit in cases) / len(cases),
        )
        for (horizon, scenario, index), cases in sorted(found.items())
    ]


def detect_coverage_drift(
    records: Sequence[ResolvedRecord],
    *,
    label: str = "80",
    window: int = DRIFT_WINDOW,
    consecutive: int = DRIFT_CONSECUTIVE,
    tolerance: float = COVERAGE_TOLERANCE,
) -> list[DriftSignal]:
    """Raise a signal for each (model, horizon) whose most recent `consecutive` windows, each
    `window` trading sessions long, all have coverage outside nominal +/- tolerance."""
    nominal = NOMINAL[label]
    signals: list[DriftSignal] = []
    for (model, horizon), members in group_by_model_and_horizon(records).items():
        dates = sorted({r.maturity_date for r in members})
        if len(dates) < window * consecutive:
            continue
        coverages: list[float] = []
        for i in range(consecutive):
            block = set(dates[len(dates) - (i + 1) * window : len(dates) - i * window])
            chunk = [r for r in members if r.maturity_date in block]
            coverages.append(empirical_coverage([r.hits[label] for r in chunk]))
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
