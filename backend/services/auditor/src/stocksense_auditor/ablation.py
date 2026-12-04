"""The evaluation of plan section 10: the same stocks, days and horizons scored under the platform
and under versions of it with a part taken away. Reads only; nothing is written to the ledger.

Each variant is replayed walk forward with the belief engine's own functions. Its trust weights
and tempering are fitted only on its own beliefs whose outcome had matured by the day asked
about, so no variant borrows another's track record or sees the future. The outcome of a case is
the one the ledger resolved for the volatility baseline's forecast, so every variant is judged
against the same bands.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date

from stocksense_belief.challenges import apply_downweights
from stocksense_belief.engine import compute_belief, probabilities_from
from stocksense_belief.lr import fit_lr_table
from stocksense_belief.reliability import (
    GAIN_SCALE,
    KAPPA,
    MAX_WEIGHT,
    ResolvedBelief,
    source_gains,
)
from stocksense_belief.tempering import DEFAULT_TAU, MIN_RECORDS, TAU_GRID
from stocksense_domain import Scenario
from stocksense_quant.comparison import (
    ORDER,
    brier,
    calibration_error,
    newey_west_test,
    ranked_probability_score,
)

from stocksense_auditor.beliefs import (
    HORIZONS,
    SOURCES,
    SymbolHistory,
    _items_for,
    _skeptic_checks,
    labelled_sessions,
    regime_check,
)

BASELINE = "volatility_baseline"
BASE_RATE = "base_rate"
PLATFORM = "learned_trust"


@dataclass(frozen=True)
class Variant:
    name: str
    title: str
    sources: tuple[str, ...] = SOURCES
    learns_trust: bool = True
    skeptic: bool = True


VARIANTS: tuple[Variant, ...] = (
    Variant("technical_alone", "Technical agent alone", sources=("technical",)),
    Variant("quant_alone", "Quant agent alone", sources=("quant",)),
    Variant("equal_trust", "Both agents, equal trust", learns_trust=False),
    Variant(PLATFORM, "Both agents, learned trust (the platform)"),
    Variant("no_skeptic", "Learned trust, no Skeptic", skeptic=False),
)
TITLES = {
    BASELINE: "Volatility baseline (ewma_normal)",
    BASE_RATE: "Base rate alone",
    **{v.name: v.title for v in VARIANTS},
}


@dataclass(frozen=True)
class Case:
    symbol: str
    horizon: int
    day: date
    maturity: date
    realised: Scenario
    baseline: Mapping[Scenario, float]


@dataclass(frozen=True)
class Scored:
    day: date
    probabilities: Mapping[Scenario, float]
    realised: Scenario


@dataclass
class RunningFit:
    """The trust weights and tempering of `reliability_weights` and `fit_tempering`, kept as
    running sums so that each resolved belief is scored once instead of every day after it."""

    n: int = 0
    gains: dict[str, float] = field(default_factory=lambda: dict.fromkeys(SOURCES, 0.0))
    losses: list[float] = field(default_factory=lambda: [0.0] * len(TAU_GRID))

    def add(self, record: ResolvedBelief) -> None:
        self.n += 1
        for source in SOURCES:
            self.gains[source] += source_gains([record], source)[0]
        for i, tau in enumerate(TAU_GRID):
            probs = probabilities_from(record.prior, record.raw, tau)
            self.losses[i] += -math.log(max(probs[record.realised], 1e-12))

    def reliability(self, source: str) -> float:
        mean = self.gains[source] / self.n if self.n else 0.0
        shrunk = (self.n / (self.n + KAPPA)) * mean
        return min(MAX_WEIGHT, max(0.0, 1.0 + GAIN_SCALE * shrunk))

    def tau(self) -> float:
        if self.n < MIN_RECORDS:
            return DEFAULT_TAU
        return min((loss / self.n, tau) for loss, tau in zip(self.losses, TAU_GRID, strict=True))[1]


Results = dict[tuple[str, int], list[Scored]]


def run_ablation(
    histories: Mapping[str, SymbolHistory],
    cases: Sequence[Case],
    *,
    test_from: date,
    progress: Callable[[date], None] | None = None,
) -> Results:
    """Replay every variant over every case in date order; keep the scores from `test_from`."""
    by_day: dict[date, list[Case]] = {}
    for case in cases:
        by_day.setdefault(case.day, []).append(case)
    fits = {(v.name, h): RunningFit() for v in VARIANTS for h in HORIZONS}
    waiting: list[tuple[date, str, int, ResolvedBelief]] = []
    results: Results = {}

    for day in sorted(by_day):
        due = [w for w in waiting if w[0] <= day]
        waiting = [w for w in waiting if w[0] > day]
        for _, name, horizon, record in sorted(due, key=lambda w: w[0]):
            fits[(name, horizon)].add(record)
        lr = fit_lr_table(
            labelled_sessions(histories, cutoff=day),
            version=f"eval-{day.isoformat()}",
            fitted_through=day,
        )
        checked = regime_check(histories, lr, day)
        mismatched = checked[1] if checked else {}
        settings = {
            key: (
                {(s, key[1]): fit.reliability(s) for s in SOURCES},
                fit.tau(),
            )
            for key, fit in fits.items()
        }
        for case in sorted(by_day[day], key=lambda c: (c.symbol, c.horizon)):
            history = histories.get(case.symbol)
            idx = history.index_of(day) if history else None
            if history is None or idx is None or case.horizon not in lr.base_rates:
                continue
            scored = day >= test_from
            if scored:
                results.setdefault((BASELINE, case.horizon), []).append(
                    Scored(day, case.baseline, case.realised)
                )
                results.setdefault((BASE_RATE, case.horizon), []).append(
                    Scored(day, dict(lr.base_rates[case.horizon]), case.realised)
                )
            for variant in VARIANTS:
                reliability, tau = settings[(variant.name, case.horizon)]
                items = [
                    item
                    for item in _items_for(
                        history, idx, case.horizon, reliability if variant.learns_trust else {}
                    )
                    if item.source in variant.sources
                ]
                if variant.skeptic:
                    items = apply_downweights(
                        items,
                        _skeptic_checks(
                            day,
                            history,
                            idx,
                            items,
                            lr,
                            case.horizon,
                            mismatched.get(case.horizon, ()),
                        ),
                    )
                belief = compute_belief(items, lr, case.horizon, tau=tau)
                if scored:
                    results.setdefault((variant.name, case.horizon), []).append(
                        Scored(day, belief.probabilities, case.realised)
                    )
                waiting.append(
                    (
                        case.maturity,
                        variant.name,
                        case.horizon,
                        ResolvedBelief(
                            realised=case.realised,
                            prior=belief.prior,
                            raw=belief.raw,
                            raw_by_source=belief.raw_by_source,
                            unit_by_source=belief.unit_raw_by_source,
                            tau=belief.tau,
                        ),
                    )
                )
        if progress:
            progress(day)
    return results


def _daily(scores: Sequence[Scored]) -> dict[date, float]:
    by_day: dict[date, list[float]] = {}
    for s in scores:
        by_day.setdefault(s.day, []).append(brier(s.probabilities, s.realised))
    return {day: sum(v) / len(v) for day, v in by_day.items()}


def _difference(results: Results, name: str, against: str, horizon: int) -> str:
    mine, other = _daily(results[(name, horizon)]), _daily(results[(against, horizon)])
    days = sorted(mine.keys() & other.keys())
    if len(days) < 2:
        return "too few days"
    test = newey_west_test([mine[d] - other[d] for d in days], lag=horizon)
    return f"{test.mean:+.5f} (p={test.p:.2f})"


def render_report(results: Results, *, test_from: date, symbols: int) -> str:
    days = sorted({s.day for scores in results.values() for s in scores})
    lines = [
        "# Evaluation: do agents, trust and the Skeptic improve the probabilities?",
        "",
        f"- Stocks: {symbols}",
        f"- Test period: {test_from.isoformat()} to {days[-1].isoformat()} "
        f"({len(days)} trading days); earlier days only warm up the fits",
        "- Lower is better in every score. Brier is summed over the three scenarios.",
        "- Differences are the mean of daily Brier differences; negative favours the row. "
        "p is two-sided, Newey-West with lag equal to the horizon.",
    ]
    for horizon in HORIZONS:
        if (BASELINE, horizon) not in results:
            continue
        cases = len(results[(BASELINE, horizon)])
        lines += [
            "",
            f"## {horizon} session(s) ahead, {cases:,} cases",
            "",
            "| Forecaster | Brier | RPS | Calibration error | Against volatility baseline "
            "| Against the platform |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for name, title in TITLES.items():
            scores = results[(name, horizon)]
            mean_brier = sum(brier(s.probabilities, s.realised) for s in scores) / len(scores)
            mean_rps = sum(
                ranked_probability_score(s.probabilities, s.realised) for s in scores
            ) / len(scores)
            ece = calibration_error([s.probabilities for s in scores], [s.realised for s in scores])
            versus = "-" if name == BASELINE else _difference(results, name, BASELINE, horizon)
            ours = "-" if name == PLATFORM else _difference(results, name, PLATFORM, horizon)
            lines.append(
                f"| {title} | {mean_brier:.5f} | {mean_rps:.5f} | {ece:.4f} | {versus} | {ours} |"
            )
        lines += ["", "Reliability of the platform's probabilities:", ""]
        lines += [
            "| Scenario | Said (bin) | Mean said | Happened | Cases |",
            "|---|---|---:|---:|---:|",
        ]
        for scenario in ORDER:
            bins: dict[int, list[tuple[float, bool]]] = {}
            for s in results[(PLATFORM, horizon)]:
                p = s.probabilities[scenario]
                bins.setdefault(min(int(p * 10), 9), []).append((p, s.realised == scenario))
            for lower, members in sorted(bins.items()):
                if len(members) < 30:
                    continue
                said = sum(p for p, _ in members) / len(members)
                happened = sum(1 for _, o in members if o) / len(members)
                lines.append(
                    f"| {scenario.value} | {lower * 10}-{lower * 10 + 10}% | {said:.1%} "
                    f"| {happened:.1%} | {len(members):,} |"
                )
    return "\n".join(lines) + "\n"
