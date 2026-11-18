from datetime import UTC, date, datetime

from stocksense_belief.evidence import EVIDENCE_TYPES
from stocksense_technical_analyst.mapping import RULES, evidence_for

SESSION = date(2026, 11, 18)
AT = datetime(2026, 11, 18, 5, 0, 30, tzinfo=UTC)


def make(signal: str, value: float, threshold: float = 100.0, z: float | None = None):  # type: ignore[no-untyped-def]
    return evidence_for(signal, value, threshold, z, symbol="INFY", session=SESSION, at=AT)


def test_every_rule_points_at_a_registered_evidence_type() -> None:
    for rule in RULES:
        for evidence_type in (rule.up, rule.down):
            assert evidence_type is None or evidence_type in EVIDENCE_TYPES, rule


def test_a_breakout_is_strong_only_when_it_clears_the_level_by_enough() -> None:
    weak = make("breakout_up", 100.2, 100.0)
    strong = make("breakout_up", 101.0, 100.0)
    assert weak is not None and weak.evidence_key == "technical.intraday_breakout_up:weak"
    assert strong is not None and strong.strength == "strong"


def test_direction_comes_from_the_sign_and_ignored_directions_make_nothing() -> None:
    up = make("trend_state", 1.0, 99.0)
    down = make("trend_state", -1.0, 101.0)
    assert up is not None and up.evidence_type.endswith("trend_up")
    assert down is not None and down.evidence_type.endswith("trend_down")
    assert make("volume_z_score", -4.5, 3.0, z=-4.5) is None  # only a surge counts
    assert make("breakout_up", -1.0) is None


def test_volume_reads_its_magnitude_from_the_z_score() -> None:
    surge = make("volume_z_score", 4.2, 3.0, z=4.2)
    assert surge is not None and surge.strength == "strong"


def test_an_unknown_signal_makes_no_evidence() -> None:
    assert make("something_new", 1.0) is None


def test_ids_are_deterministic_and_clusters_group_a_symbols_day() -> None:
    a = make("vwap_deviation_extreme", 0.03, 0.01)
    b = make("vwap_deviation_extreme", 0.03, 0.01)
    c = make("breakout_up", 101.0, 100.0)
    assert a is not None and b is not None and c is not None
    assert a.evidence_id == b.evidence_id != c.evidence_id
    assert a.cluster_id == c.cluster_id == "INFY|2026-11-18|intraday_price_action"
