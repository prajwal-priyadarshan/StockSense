"""Trust fitted without its own feedback, and evidence that has not worked in today's regime."""

from datetime import date

from stocksense_belief.challenges import apply_downweights
from stocksense_belief.engine import WeightedEvidence, compute_belief
from stocksense_belief.lr import LRTable
from stocksense_belief.regimes import regime_mismatches
from stocksense_belief.reliability import ResolvedBelief, reliability_weights
from stocksense_domain import Scenario

UP, FLAT, DOWN = Scenario.RERATE, Scenario.RANGE, Scenario.DERATE
PRIOR = {UP: 0.2, FLAT: 0.6, DOWN: 0.2}
KEY = "technical.gap_up:weak"


def _table(tilt: float, n: int = 500, key: str = KEY) -> LRTable:
    return LRTable(
        "t",
        date(2026, 12, 4),
        {1: PRIOR},
        {1: 1000},
        {(key, 1): {UP: 1.0 + tilt, FLAT: 1.0, DOWN: 1.0 - tilt}},
        {(key, 1): n},
    )


class _Downweight:
    action, target_keys, factor = "downweight", (KEY,), 0.5


def test_the_unit_contribution_ignores_trust_but_keeps_the_skeptics_cut() -> None:
    item = WeightedEvidence(KEY, "technical", "c", 0, 1.0, reliability=0.2)
    plain = compute_belief([item], _table(0.5), 1)
    full = compute_belief([WeightedEvidence(KEY, "technical", "c", 0, 1.0)], _table(0.5), 1)
    assert plain.unit_raw_by_source["technical"][UP] == full.raw_by_source["technical"][UP]
    cut = compute_belief(apply_downweights([item], [_Downweight()]), _table(0.5), 1)
    assert cut.unit_raw_by_source["technical"][UP] == 0.5 * full.raw_by_source["technical"][UP]
    assert cut.raw_by_source["technical"][UP] == 0.5 * plain.raw_by_source["technical"][UP]


def test_a_silenced_source_that_is_right_can_earn_trust_back() -> None:
    silent = {UP: 0.0, FLAT: 0.0, DOWN: 0.0}
    unit = {UP: 1.5, FLAT: 0.0, DOWN: -1.5}
    without = ResolvedBelief(UP, PRIOR, silent, {"technical": silent}, 1.0)
    with_unit = ResolvedBelief(UP, PRIOR, silent, {"technical": silent}, 1.0, {"technical": unit})
    assert reliability_weights([without] * 600, ["technical"])["technical"] == 1.0
    assert reliability_weights([with_unit] * 600, ["technical"])["technical"] > 1.0


def test_evidence_that_points_the_other_way_in_this_regime_is_a_mismatch() -> None:
    assert regime_mismatches(_table(0.4), _table(-0.2), 1) == (KEY,)
    assert regime_mismatches(_table(0.4), _table(0.2), 1) == ()


def test_a_few_cases_or_no_overall_lean_prove_nothing() -> None:
    assert regime_mismatches(_table(0.4), _table(-0.2, n=40), 1) == ()
    assert regime_mismatches(_table(0.005), _table(-0.2), 1) == ()
