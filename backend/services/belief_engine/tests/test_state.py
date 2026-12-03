"""The belief engine core: validation, determinism, rebuild equals live, decay (E-04 to E-38)."""

from __future__ import annotations

import random
import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from stocksense_belief_engine.state import (
    AFTER_WATERMARK,
    BAD_HALF_LIFE,
    KEY_MISMATCH,
    KNOWN_BEFORE_VALID,
    NO_LR_ENTRY,
    UNKNOWN_SOURCE,
    UNKNOWN_TYPE,
    BeliefState,
    LiveEvidence,
    canonical,
    rebuild,
)
from stocksense_belief_engine.testing import (  # noqa: F401
    AS_OF,
    BEAR,
    BULL,
    NEUTRAL,
    _between,
    _config,
    _ev,
    _lr,
    _state,
)
from stocksense_domain import Scenario

# --- validation: reject, do not repair (E-14 to E-19) ---


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"evidence_type": "technical.made_up"}, UNKNOWN_TYPE),
        ({"strength": "weak"}, KEY_MISMATCH),
        ({"source": "rumour"}, UNKNOWN_SOURCE),
        ({"half_life_sessions": 0.0}, BAD_HALF_LIFE),
        ({"half_life_sessions": 500.0}, BAD_HALF_LIFE),
        ({"known_time": datetime(2026, 11, 16, 5, 0, tzinfo=UTC)}, KNOWN_BEFORE_VALID),
        ({"valid_date": AS_OF + timedelta(days=1)}, AFTER_WATERMARK),
    ],
)
def test_bad_evidence_is_rejected_with_a_reason(change: dict[str, object], reason: str) -> None:
    from dataclasses import replace

    state = BeliefState(_config(), _between)
    ev = replace(_ev(1), **change)  # type: ignore[arg-type]
    if "valid_date" in change:
        ev = replace(ev, known_time=datetime(2026, 11, 19, 5, 0, tzinfo=UTC))
    assert state.apply(ev, AS_OF) == reason
    assert state.evidence_for("INFY") == []


def test_a_key_the_lr_table_has_never_seen_is_rejected_not_defaulted() -> None:
    state = BeliefState(_config(), _between)
    assert state.apply(_ev(1, "technical.cross_up:strong"), AS_OF) == NO_LR_ENTRY
    lenient = BeliefState(_config(strict_lr=False), _between)
    assert lenient.apply(_ev(1, "technical.cross_up:strong"), AS_OF) is None


def test_the_same_evidence_twice_changes_nothing() -> None:
    once = _state(_ev(1))
    twice = _state(_ev(1), _ev(1))
    assert canonical(once.belief("INFY", 5, AS_OF)) == canonical(twice.belief("INFY", 5, AS_OF))  # type: ignore[arg-type]


# --- the update rule's properties (E-38) ---


def test_neutral_evidence_is_a_no_op_on_the_probabilities() -> None:
    # Three independent supporting items, so no cluster carries over 60 percent of the weight and
    # the Skeptic's concentration check stays quiet either way (a lone item would be downweighted,
    # and adding a neutral one lifts that, which is the Skeptic working, not a leak).
    base = [_ev(1), _ev(2), _ev(3)]
    bare = _state(*base).belief("INFY", 5, AS_OF)
    with_neutral = _state(*base, _ev(4, NEUTRAL)).belief("INFY", 5, AS_OF)
    assert bare is not None and with_neutral is not None
    for s in Scenario:
        assert with_neutral.result.probabilities[s] == pytest.approx(bare.result.probabilities[s])


def test_supporting_evidence_never_lowers_the_supported_scenario() -> None:
    one = _state(_ev(1)).belief("INFY", 5, AS_OF)
    two = _state(_ev(1), _ev(2)).belief("INFY", 5, AS_OF)
    assert one is not None and two is not None
    assert two.result.probabilities[Scenario.RERATE] >= one.result.probabilities[Scenario.RERATE]
    assert two.result.probabilities[Scenario.DERATE] <= one.result.probabilities[Scenario.DERATE]


def test_five_items_in_one_story_move_the_belief_less_than_five_independent_ones() -> None:
    same = _state(*[_ev(i, cluster="one-story") for i in range(5)]).belief("INFY", 5, AS_OF)
    apart = _state(*[_ev(i) for i in range(5)]).belief("INFY", 5, AS_OF)
    assert same is not None and apart is not None
    assert same.result.probabilities[Scenario.RERATE] < apart.result.probabilities[Scenario.RERATE]


def test_probabilities_are_a_simplex_and_strictly_inside_zero_one() -> None:
    state = _state(*[_ev(i) for i in range(40)])
    belief = state.belief("INFY", 20, AS_OF)
    assert belief is not None
    probs = list(belief.result.probabilities.values())
    assert sum(probs) == pytest.approx(1.0)
    assert all(0.0 < p < 1.0 for p in probs)


def test_conflicting_equal_evidence_leaves_no_clear_view() -> None:
    belief = _state(_ev(1, BULL), _ev(2, BEAR)).belief("INFY", 5, AS_OF)
    assert belief is not None
    assert belief.no_edge  # the leader is below the floor, or the weight is too thin


# --- decay (E-04) ---


def test_decay_tick_pulls_a_belief_back_toward_its_prior() -> None:
    state = _state(_ev(1, valid=AS_OF))
    prior = _lr().base_rates[5][Scenario.RERATE]
    distances = []
    for days in (0, 2, 5, 10, 20):
        later = AS_OF + timedelta(days=days)
        belief = state.belief("INFY", 5, later)
        assert belief is not None
        distances.append(abs(belief.result.probabilities[Scenario.RERATE] - prior))
    assert distances == sorted(distances, reverse=True)  # monotonically closer to the prior


def test_decay_tick_drops_evidence_past_the_lookback_and_covers_every_symbol() -> None:
    state = _state(
        _ev(1, symbol="INFY"), _ev(2, symbol="TCS"), _ev(3, symbol="OLD", valid=date(2026, 8, 3))
    )
    out = state.decay_tick(AS_OF)
    assert {b.symbol for b in out} == {"INFY", "TCS"}
    assert state.evidence_for("OLD") == []


# --- determinism and rebuild equals live (E-05, E-07, E-08) ---


def _events(seed: int, n: int) -> list[LiveEvidence]:
    rng = random.Random(seed)
    keys = [BULL, BEAR, NEUTRAL]
    out = []
    for i in range(n):
        out.append(
            _ev(
                i,
                rng.choice(keys),
                symbol=rng.choice(["INFY", "TCS", "SBIN"]),
                valid=AS_OF - timedelta(days=rng.randint(0, 6)),
                cluster=f"c-{rng.randint(0, 6)}",
                known=datetime(2026, 11, 11, 11, 0, tzinfo=UTC) + timedelta(minutes=7 * i),
            )
        )
    return out


def _all(state: BeliefState) -> list[str]:
    return [canonical(b) for s in state.symbols for b in state.beliefs_for(s, AS_OF)]


@given(seed=st.integers(0, 10_000), n=st.integers(1, 40))
@settings(max_examples=40, deadline=None)
def test_rebuild_equals_live_and_arrival_order_does_not_matter(seed: int, n: int) -> None:
    events = _events(seed, n)
    live = BeliefState(_config(), _between)
    for ev in events:  # arrival order
        live.apply(ev, AS_OF)
    shuffled = list(events)
    random.Random(seed + 1).shuffle(shuffled)
    built = rebuild(
        _config(), _between, shuffled, as_of=AS_OF, known_before=datetime(2026, 11, 18, tzinfo=UTC)
    )
    assert _all(live) == _all(built)


def test_two_rebuilds_are_byte_identical() -> None:
    args = dict(as_of=AS_OF, known_before=datetime(2026, 11, 18, tzinfo=UTC))
    first = rebuild(_config(), _between, _events(7, 60), **args)  # type: ignore[arg-type]
    second = rebuild(_config(), _between, _events(7, 60), **args)  # type: ignore[arg-type]
    assert "\n".join(_all(first)) == "\n".join(_all(second))


def test_rebuild_as_of_an_earlier_instant_ignores_later_evidence() -> None:
    events = _events(3, 30)
    cutoff = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)
    state = rebuild(_config(), _between, events, as_of=AS_OF, known_before=cutoff)
    assert all(ev.known_time <= cutoff for s in state.symbols for ev in state.evidence_for(s))


def test_the_version_changes_only_when_the_inputs_change() -> None:
    a = _state(_ev(1)).belief("INFY", 5, AS_OF)
    b = _state(_ev(1)).belief("INFY", 5, AS_OF)
    c = _state(_ev(1), _ev(2)).belief("INFY", 5, AS_OF)
    assert a is not None and b is not None and c is not None
    assert a.version == b.version != c.version


# --- the evidence flood (E-40) is the publisher's job; see test_service ---


def test_a_belief_that_turns_from_no_edge_to_edge_is_a_new_version() -> None:
    # The ledger keeps one row per version (ON CONFLICT DO NOTHING). If the version ignored the
    # no-edge outcome, a belief written while the data was stale would shadow the fresh one for the
    # whole day, and the screener (which reads the ledger) would keep showing it as no edge.
    stale = _state(_ev(1))
    stale.note_bar("INFY", AS_OF - timedelta(days=10))
    fresh = _state(_ev(1))
    fresh.note_bar("INFY", AS_OF)
    a = stale.belief("INFY", 5, AS_OF)
    b = fresh.belief("INFY", 5, AS_OF)
    assert a is not None and b is not None
    assert "market data is stale" in a.no_edge_reasons
    assert "market data is stale" not in b.no_edge_reasons
    assert a.version != b.version


def test_a_belief_with_an_edge_has_a_version_distinct_from_the_pre_outcome_version() -> None:
    # Versions written before the outcome joined the hash were digests of the inputs alone. A belief
    # with no reasons must not hash back to that value, or it would collide with the old stale row.
    from stocksense_belief_engine.state import _digest

    fresh = _state(*(_ev(n) for n in range(1, 6)))
    fresh.note_bar("INFY", AS_OF)
    belief = fresh.belief("INFY", 5, AS_OF)
    assert belief is not None
    assert belief.no_edge_reasons == ()
    inputs_only = _digest(
        [
            "INFY",
            "5",
            AS_OF.isoformat(),
            fresh.config.lr.version,
            repr(fresh.config.tau[5]),
            *(
                f"{k[0]}:{k[1]}={fresh.config.reliability[k]!r}"
                for k in sorted(fresh.config.reliability)
            ),
            *(f"ev-{n}" for n in range(1, 6)),
        ]
    )
    assert belief.version != inputs_only


def test_the_engine_never_mentions_a_tenant() -> None:
    """Beliefs are class S: shared, market-wide, with no tenant anywhere (E-01)."""
    source = Path(__file__).resolve().parents[1] / "src" / "stocksense_belief_engine"
    for path in source.glob("*.py"):
        text = re.sub(r'""".*?"""', "", path.read_text(), flags=re.S)  # docstrings may explain
        assert "tenant_id" not in text, f"{path.name} references tenant_id"


# --- adversarial fixtures (E-39) ---


def test_one_story_dominating_the_weight_is_challenged() -> None:
    state = _state(*[_ev(i, cluster="rumour") for i in range(6)], _ev(99, BEAR, cluster="other"))
    belief = state.belief("INFY", 5, AS_OF)
    assert belief is not None
    assert any(c.check == "concentration" for c in belief.challenges)


def test_an_evidence_storm_from_one_source_cannot_exceed_the_cluster_discount() -> None:
    """Five hundred items in one cluster weigh 1/sqrt(500) each, so the cluster counts as about
    sqrt(500) items, not 500: the storm carries a small fraction of the weight of 500 independent
    items. (With this toy table even the discounted weight is enough to saturate the belief, so the
    claim is about the weight, not the probability.)"""
    storm = _state(*[_ev(i, cluster="storm") for i in range(500)]).belief("INFY", 5, AS_OF)
    sane = _state(*[_ev(i) for i in range(500)]).belief("INFY", 5, AS_OF)
    assert storm is not None and sane is not None
    assert storm.result.total_weight < 0.1 * sane.result.total_weight
    assert storm.result.probabilities[Scenario.RERATE] <= sane.result.probabilities[Scenario.RERATE]


def test_challenges_never_raise_confidence() -> None:
    from stocksense_agents.skeptic import Challenge

    state = _state(*[_ev(i, cluster=f"c{i}") for i in range(3)])
    before = state.belief("INFY", 5, AS_OF)
    state.add_challenge("INFY", "x", Challenge("manual", "downweight", (BULL,), 0.4))
    after = state.belief("INFY", 5, AS_OF)
    assert before is not None and after is not None
    assert (
        after.result.probabilities[Scenario.RERATE] <= before.result.probabilities[Scenario.RERATE]
    )
    assert (
        after.result.probabilities[Scenario.DERATE] >= before.result.probabilities[Scenario.DERATE]
    )


def test_a_belief_resting_on_one_fact_is_challenged_as_fragile_and_a_robust_one_is_not() -> None:
    from stocksense_belief.challenges import SENSITIVITY_WIDEN

    # One bullish fact against one bearish fact of similar weight: drop either and the leader flips.
    fragile = _state(_ev(1, BULL, cluster="a"), _ev(2, BEAR, cluster="b")).belief("INFY", 5, AS_OF)
    assert fragile is not None
    sensitivity = [c for c in fragile.challenges if c.check == "sensitivity"]
    assert sensitivity and sensitivity[0].action == "widen"
    assert sensitivity[0].factor == SENSITIVITY_WIDEN and sensitivity[0].target_keys

    # Ten independent supporting facts: no single one decides it.
    robust = _state(*[_ev(i, BULL, cluster=f"c{i}") for i in range(10)]).belief("INFY", 5, AS_OF)
    assert robust is not None
    assert not [c for c in robust.challenges if c.check == "sensitivity"]


def test_a_suspect_price_jump_leads_the_no_edge_reasons_from_the_rule_date_on() -> None:
    state = _state(_ev(1))
    state.note_price_jump("INFY", "price moved -48% in one session: likely a split or bonus")
    later = date(2026, 12, 7)
    belief = state.belief("INFY", 5, later)
    assert belief is not None and belief.no_edge_reasons[0].startswith("price moved -48%")
    before = state.belief("INFY", 5, AS_OF)  # earlier days must rebuild exactly as stored
    assert before is not None
    assert not any("price moved" in reason for reason in before.no_edge_reasons)
