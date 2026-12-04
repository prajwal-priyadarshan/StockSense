from datetime import date

import pytest
from stocksense_auditor.ablation import (
    BASELINE,
    PLATFORM,
    VARIANTS,
    Case,
    RunningFit,
    render_report,
    run_ablation,
)
from stocksense_auditor.beliefs import SOURCES, build_history
from stocksense_belief.reliability import ResolvedBelief, reliability_weights
from stocksense_belief.tempering import MIN_RECORDS, fit_tempering
from stocksense_domain import Scenario


def _record(i: int) -> ResolvedBelief:
    prior = {Scenario.RERATE: 0.15, Scenario.RANGE: 0.7, Scenario.DERATE: 0.15}
    part = {Scenario.RERATE: 0.3 * (i % 3), Scenario.RANGE: 0.0, Scenario.DERATE: -0.1}
    realised = (Scenario.RERATE, Scenario.RANGE, Scenario.RANGE)[i % 3]
    return ResolvedBelief(
        realised=realised, prior=prior, raw=part, raw_by_source={"technical": part}, tau=1.0
    )


def test_the_running_fit_matches_the_engines_own_fits() -> None:
    records = [_record(i) for i in range(MIN_RECORDS + 20)]
    running = RunningFit()
    for record in records:
        running.add(record)
    expected = reliability_weights(records, SOURCES)
    assert {s: running.reliability(s) for s in SOURCES} == pytest.approx(expected)
    assert running.tau() == fit_tempering(records)


class _Bar:
    def __init__(self, day: int, close: float) -> None:
        from datetime import UTC, datetime, timedelta

        self.bar_start = datetime(2026, 1, 1, 4, tzinfo=UTC) + timedelta(days=day)
        self.open = self.close = close
        self.volume = 1000 + (5000 if day % 17 == 0 else 0)


def test_every_variant_is_scored_on_the_same_cases_from_the_test_day() -> None:
    closes = [100 + (i % 7) - (i % 11) * 0.5 + i * 0.05 for i in range(200)]
    history = build_history("TCS", [_Bar(i, c) for i, c in enumerate(closes)])
    flat = {Scenario.RERATE: 0.16, Scenario.RANGE: 0.68, Scenario.DERATE: 0.16}
    cases = [
        Case("TCS", 1, history.dates[i], history.dates[i + 1], Scenario.RANGE, flat)
        for i in range(160, 190)
    ]
    results = run_ablation({"TCS": history}, cases, test_from=history.dates[170])
    counts = {name: len(scores) for (name, _), scores in results.items()}
    assert set(counts.values()) == {20}
    assert len(counts) == len(VARIANTS) + 2
    assert min(s.day for s in results[(PLATFORM, 1)]) == history.dates[170]
    report = render_report(results, test_from=date(2026, 4, 21), symbols=1)
    assert "Volatility baseline" in report and (BASELINE, 1) in results
