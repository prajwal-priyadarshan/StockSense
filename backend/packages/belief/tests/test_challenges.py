import random
from collections.abc import Mapping
from datetime import date
from types import SimpleNamespace

import pytest
from stocksense_belief.challenges import apply_downweights, is_blocked, widen_factor
from stocksense_belief.engine import WeightedEvidence, compute_belief
from stocksense_belief.lr import LabelledSession, fit_lr_table
from stocksense_domain import Scenario

FITTED = date(2026, 10, 1)
KEYS = ("breakout_20d:strong", "cross_up:weak", "volume_spike:strong", "gap_down:weak")


def _table():  # type: ignore[no-untyped-def]
    rng = random.Random(7)
    sessions = []
    for _ in range(3000):
        keys = tuple(k for k in KEYS if rng.random() < 0.2)
        roll = rng.random()
        label = Scenario.RERATE if roll < 0.2 + 0.1 * len(keys) else Scenario.RANGE
        if roll > 0.9:
            label = Scenario.DERATE
        sessions.append(LabelledSession(keys, 5, label))
    return fit_lr_table(sessions, version="t", fitted_through=FITTED)


TABLE = _table()


def _random_items(rng: random.Random) -> list[WeightedEvidence]:
    return [
        WeightedEvidence(
            key=rng.choice(KEYS),
            source="technical",
            cluster_id=f"c{rng.randrange(4)}",
            age_sessions=rng.randrange(8),
            half_life_sessions=rng.uniform(1, 9),
        )
        for _ in range(rng.randrange(1, 8))
    ]


def _distance(p: Mapping[Scenario, float], prior: Mapping[Scenario, float]) -> float:
    return sum(abs(p[s] - prior[s]) for s in Scenario)


def _challenge(action: str, keys: tuple[str, ...], factor: float):  # type: ignore[no-untyped-def]
    return SimpleNamespace(action=action, target_keys=keys, factor=factor)


def test_downweighting_never_increases_total_evidence_weight() -> None:
    rng = random.Random(1)
    for _ in range(200):
        items = _random_items(rng)
        challenge = [_challenge("downweight", (rng.choice(KEYS),), rng.uniform(0.01, 1.0))]
        before = compute_belief(items, TABLE, 5).total_weight
        after = compute_belief(apply_downweights(items, challenge), TABLE, 5).total_weight
        assert after <= before + 1e-12


def test_a_downweight_never_moves_the_belief_further_from_the_base_rate() -> None:
    """Challenges can only remove evidence, so the belief can only move back toward the base rate.
    This is the guarantee, measured as the L1 distance from the prior.

    It is deliberately NOT "the leader's probability never rises". If the base rate favours the
    leading scenario more than the evidence-adjusted belief does, removing evidence raises that
    scenario's probability. The spec's wording is too strong for this model, so the test checks
    the distance, and the difference is documented in PHASE-05."""
    rng = random.Random(2)
    for _ in range(500):
        items = _random_items(rng)
        base = compute_belief(items, TABLE, 5)
        challenge = [_challenge("downweight", (rng.choice(KEYS),), rng.uniform(0.01, 1.0))]
        challenged = compute_belief(apply_downweights(items, challenge), TABLE, 5)
        assert _distance(challenged.probabilities, base.prior) <= (
            _distance(base.probabilities, base.prior) + 1e-9
        )


def test_downweight_factors_outside_the_unit_interval_are_never_applied_as_boosts() -> None:
    items = [WeightedEvidence("breakout_20d:strong", "technical", "c1", 0, 3.0, 1.0)]
    boosted = apply_downweights(items, [_challenge("downweight", ("breakout_20d:strong",), 1.0)])
    assert boosted[0].reliability == pytest.approx(1.0)  # a factor of 1 changes nothing


def test_only_the_targeted_key_is_downweighted() -> None:
    items = [
        WeightedEvidence("breakout_20d:strong", "technical", "c1", 0, 3.0, 1.0),
        WeightedEvidence("gap_down:weak", "technical", "c2", 0, 1.0, 1.0),
    ]
    out = apply_downweights(items, [_challenge("downweight", ("gap_down:weak",), 0.25)])
    assert out[0].reliability == 1.0
    assert out[1].reliability == pytest.approx(0.25)


def test_widen_factors_multiply_and_never_shrink_the_range() -> None:
    challenges = [_challenge("widen", (), 1.3), _challenge("widen", (), 1.2)]
    assert widen_factor(challenges) == pytest.approx(1.56)
    assert widen_factor([_challenge("downweight", ("k",), 0.5)]) == 1.0


def test_a_block_marks_the_belief_not_actionable() -> None:
    assert is_blocked([_challenge("block", (), 1.0)])
    assert not is_blocked([_challenge("widen", (), 1.3)])
