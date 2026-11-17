from datetime import date

from stocksense_agents.skeptic import run_skeptic
from stocksense_observability.metrics import REGISTRY


def _count(check: str) -> float:
    return REGISTRY.get_sample_value("stocksense_challenges_total", {"check": check}) or 0.0


def test_each_raised_challenge_is_counted_by_check() -> None:
    stale_before, look_before = _count("staleness"), _count("look_ahead")
    challenges = run_skeptic(
        as_of=date(2026, 10, 20),
        last_bar=date(2026, 10, 1),  # more than 4 calendar days old
        evidence_dates={"gap_up:strong": date(2026, 10, 25)},  # dated after the belief
        key_weights={},
        cluster_weights={},
        cluster_keys={},
        observations={},
        total_weight=0.0,
    )
    assert {c.check for c in challenges} == {"staleness", "look_ahead"}
    assert _count("staleness") == stale_before + 1
    assert _count("look_ahead") == look_before + 1


def test_no_challenge_means_nothing_is_counted() -> None:
    before = {c: _count(c) for c in ("staleness", "look_ahead", "conflict")}
    assert (
        run_skeptic(
            as_of=date(2026, 10, 2),
            last_bar=date(2026, 10, 1),
            evidence_dates={},
            key_weights={},
            cluster_weights={},
            cluster_keys={},
            observations={},
            total_weight=0.0,
        )
        == []
    )
    assert {c: _count(c) for c in before} == before
