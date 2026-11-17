import math
import random
from datetime import date

import pytest
from stocksense_belief.engine import compute_belief, softmax
from stocksense_belief.lr import LabelledSession, fit_lr_table
from stocksense_domain import Scenario

FITTED = date(2026, 10, 1)


def _table(favour: Scenario = Scenario.RERATE, n: int = 2000):
    """A table where key 'a:strong' fires on sessions that realise `favour` more often."""
    sessions: list[LabelledSession] = []
    for i in range(n):
        if i % 2 == 0:
            label = favour if i % 4 != 0 else Scenario.RANGE
            sessions.append(LabelledSession(("a:strong",), 5, label))
        else:
            sessions.append(LabelledSession((), 5, Scenario.RANGE if i % 3 else Scenario.DERATE))
    return fit_lr_table(sessions, version="t", fitted_through=FITTED)


def _item(key="a:strong", cluster="c1", age=0, half_life=3.0, source="technical", reliability=1.0):
    from stocksense_belief.engine import WeightedEvidence

    return WeightedEvidence(
        key=key,
        source=source,
        cluster_id=cluster,
        age_sessions=age,
        half_life_sessions=half_life,
        reliability=reliability,
    )


def test_with_no_evidence_the_belief_is_the_base_rate_prior() -> None:
    table = _table()
    belief = compute_belief([], table, 5)
    for s in Scenario:
        assert belief.probabilities[s] == pytest.approx(table.base_rates[5][s])


def test_supportive_evidence_raises_the_probability_of_the_favoured_scenario() -> None:
    table = _table(Scenario.RERATE)
    prior = compute_belief([], table, 5).probabilities[Scenario.RERATE]
    posterior = compute_belief([_item()], table, 5).probabilities[Scenario.RERATE]
    assert posterior > prior


def test_probabilities_always_sum_to_one() -> None:
    table = _table()
    rng = random.Random(0)
    for _ in range(50):
        items = [
            _item(
                cluster=f"c{rng.randrange(4)}", age=rng.randrange(10), half_life=rng.uniform(1, 9)
            )
            for _ in range(rng.randrange(6))
        ]
        probs = compute_belief(items, table, 5).probabilities
        assert sum(probs.values()) == pytest.approx(1.0)
        assert all(0.0 < p < 1.0 for p in probs.values())


def test_a_cluster_of_n_items_counts_as_sqrt_n_not_n() -> None:
    table = _table()
    same_cluster = compute_belief([_item(cluster="one") for _ in range(4)], table, 5)
    separate = compute_belief([_item(cluster=f"c{i}") for i in range(4)], table, 5)
    assert same_cluster.total_weight == pytest.approx(4 / math.sqrt(4))
    assert separate.total_weight == pytest.approx(4.0)


def test_weight_halves_each_half_life() -> None:
    table = _table()
    belief = compute_belief([_item(age=3, half_life=3.0)], table, 5)
    assert belief.total_weight == pytest.approx(0.5)


def test_reliability_scales_an_items_weight() -> None:
    table = _table()
    full = compute_belief([_item(reliability=1.0)], table, 5)
    half = compute_belief([_item(reliability=0.5)], table, 5)
    assert half.total_weight == pytest.approx(full.total_weight / 2)


def test_tempering_scales_the_evidence_term_in_log_odds() -> None:
    table = _table()
    items = [_item(), _item(cluster="c2", age=1)]
    once = compute_belief(items, table, 5, tau=1.0)
    twice = compute_belief(items, table, 5, tau=2.0)
    for s in Scenario:
        assert twice.raw[s] == pytest.approx(once.raw[s])  # raw sums are untempered
    assert twice.probabilities != once.probabilities


def test_result_is_bit_identical_regardless_of_input_order() -> None:
    table = _table()
    items = [
        _item(cluster=f"c{i % 3}", age=i % 5, key="a:strong" if i % 2 else "a:strong")
        for i in range(12)
    ]
    forward = compute_belief(items, table, 5).probabilities
    reverse = compute_belief(list(reversed(items)), table, 5).probabilities
    assert forward == reverse


def test_negative_tau_is_rejected_and_zero_tau_gives_the_base_rate() -> None:
    table = _table()
    with pytest.raises(ValueError, match="tau"):
        compute_belief([], table, 5, tau=-0.1)
    belief = compute_belief([_item(), _item(cluster="c2")], table, 5, tau=0.0)
    for s in Scenario:
        assert belief.probabilities[s] == pytest.approx(table.base_rates[5][s])


def test_softmax_is_shift_invariant() -> None:
    a = softmax({Scenario.RERATE: 1.0, Scenario.RANGE: 0.0, Scenario.DERATE: -1.0})
    b = softmax({Scenario.RERATE: 101.0, Scenario.RANGE: 100.0, Scenario.DERATE: 99.0})
    for s in Scenario:
        assert a[s] == pytest.approx(b[s])
