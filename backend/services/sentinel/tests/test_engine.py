import uuid
from datetime import UTC, datetime, timedelta

from stocksense_alerts.sentinel import Rule, SubjectState
from stocksense_sentinel.engine import RuleIndex

T0 = datetime(2026, 11, 17, 6, 0, tzinfo=UTC)
A, B = uuid.UUID(int=1), uuid.UUID(int=2)
PROBS_LOW = {"rerate": 0.2, "range": 0.5, "derate": 0.30}
PROBS_HIGH = {"rerate": 0.1, "range": 0.4, "derate": 0.50}


def rule(rule_id: str, expr: str, hours: float = 24) -> Rule:
    return Rule.parse(rule_id, expr, cooldown=timedelta(hours=hours))


def test_a_rule_fires_once_on_the_crossing_then_stays_quiet_while_true() -> None:
    index = RuleIndex()
    index.replace_rules(A, [rule("r", "belief.derate.5 > 0.40")])
    first, changed = index.on_belief("INFY", 5, PROBS_LOW, T0)
    assert first == [] and changed == []  # below the threshold: nothing
    fired, changed = index.on_belief("INFY", 5, PROBS_HIGH, T0 + timedelta(minutes=1))
    assert [a.alert.subject for a in fired] == ["INFY"] and changed
    again, _ = index.on_belief("INFY", 5, PROBS_HIGH, T0 + timedelta(minutes=2))
    assert again == []  # a level, not a crossing


def test_only_rules_on_the_events_metrics_are_looked_at() -> None:
    index = RuleIndex()
    index.replace_rules(
        A, [rule("on5", "belief.derate.5 > 0.40"), rule("on20", "belief.derate.20 > 0.40")]
    )
    fired, _ = index.on_belief("INFY", 5, PROBS_HIGH, T0)
    assert [a.alert.rule_id for a in fired] == ["on5"]  # the horizon-20 rule is not touched


def test_tenants_are_independent() -> None:
    index = RuleIndex()
    index.replace_rules(A, [rule("same", "belief.derate.5 > 0.40")])
    index.replace_rules(B, [rule("same", "belief.derate.5 > 0.90")])
    fired, _ = index.on_belief("INFY", 5, PROBS_HIGH, T0)
    assert [a.tenant_id for a in fired] == [A]  # B's higher threshold is not crossed


def test_cooldown_suppresses_a_recross_and_persisted_state_is_respected() -> None:
    index = RuleIndex()
    index.replace_rules(A, [rule("r", "belief.derate.5 > 0.40", hours=1)])
    index.load_states(A, {("r", "INFY"): SubjectState(active=False, last_fired=T0)})
    fired, _ = index.on_belief("INFY", 5, PROBS_HIGH, T0 + timedelta(minutes=10))
    assert fired == []  # inside the cooldown from an alert the end-of-day job already fired
    fired, _ = index.on_belief("INFY", 5, PROBS_LOW, T0 + timedelta(minutes=20))
    fired, _ = index.on_belief("INFY", 5, PROBS_HIGH, T0 + timedelta(hours=2))
    assert len(fired) == 1


def test_replacing_rules_drops_the_old_ones() -> None:
    index = RuleIndex()
    index.replace_rules(A, [rule("r", "belief.derate.5 > 0.40")])
    index.replace_rules(A, [])
    assert index.rule_count(A) == 0
    assert index.on_belief("INFY", 5, PROBS_HIGH, T0) == ([], [])


def test_the_hourly_cap_holds_back_pushes_but_counts_them_and_never_blocks_on_an_outage() -> None:
    import asyncio

    from stocksense_quotas import Dimension, QuotaExceeded
    from stocksense_sentinel.engine import DeliveryLimiter

    class Quota:
        def __init__(self, allowed: int) -> None:
            self.allowed, self.used = allowed, 0

        async def consume(self, ctx: object, dim: Dimension) -> int:
            assert dim is Dimension.ALERTS
            self.used += 1
            if self.used > self.allowed:
                raise QuotaExceeded(dim, self.allowed, self.used, T0)
            return self.used

    async def go() -> None:
        limiter = DeliveryLimiter(Quota(2))
        results = [await limiter.allow(object(), A) for _ in range(4)]
        assert results == [True, True, False, False]
        assert limiter.digested == {A: 2}

        class Down:
            async def consume(self, ctx: object, dim: Dimension) -> int:
                raise ConnectionError("redis down")

        assert await DeliveryLimiter(Down()).allow(object(), A) is True

    asyncio.run(go())


# --- richer rule kinds and scope (G-14, G-15) ---


def test_shift_no_edge_and_driver_metrics_are_available_to_rules() -> None:
    index = RuleIndex()
    index.replace_rules(
        A,
        [
            rule("moved", "belief.shift.5 > 0.10"),
            rule("flip", "belief.no_edge.5 > 0.5"),
            rule("vol", "belief.driver.quant.vol_regime_high_strong.5 > 0.5"),
        ],
    )
    quiet = {"rerate": 0.2, "range": 0.6, "derate": 0.2}
    moved = {"rerate": 0.45, "range": 0.40, "derate": 0.15}
    first, _ = index.on_belief("INFY", 5, quiet, T0, no_edge=False)
    assert first == []  # nothing to compare against yet, an edge, no driver
    fired, _ = index.on_belief(
        "INFY", 5, moved, T0 + timedelta(minutes=10), no_edge=True,
        top_keys=[("quant.vol_regime_high:strong", 0.8)],
    )  # fmt: skip
    assert sorted(a.alert.rule_id for a in fired) == ["flip", "moved", "vol"]


def test_a_shift_older_than_the_window_does_not_count() -> None:
    index = RuleIndex()
    index.replace_rules(A, [rule("moved", "belief.shift.5 > 0.10")])
    index.on_belief("INFY", 5, {"rerate": 0.2, "range": 0.6, "derate": 0.2}, T0)
    later, _ = index.on_belief(
        "INFY", 5, {"rerate": 0.5, "range": 0.3, "derate": 0.2}, T0 + timedelta(hours=2)
    )
    assert later == []  # two hours is not a 15 minute shift


def test_watchlist_and_holdings_rules_fire_only_for_their_symbols() -> None:
    index = RuleIndex()
    scoped = [
        Rule.parse("watch", "belief.derate.5 > 0.40", scope="watchlist"),
        Rule.parse("held", "belief.derate.5 > 0.40", scope="holdings"),
        Rule.parse("all", "belief.derate.5 > 0.40"),
    ]
    index.replace_rules(A, scoped)
    index.set_scopes(A, watchlist={"INFY", "TCS"}, holdings={"TCS"})
    high = {"rerate": 0.1, "range": 0.4, "derate": 0.5}
    infy, _ = index.on_belief("INFY", 5, high, T0)
    assert sorted(a.alert.rule_id for a in infy) == ["all", "watch"]
    tcs, _ = index.on_belief("TCS", 5, high, T0)
    assert sorted(a.alert.rule_id for a in tcs) == ["all", "held", "watch"]
    sbin, _ = index.on_belief("SBIN", 5, high, T0)
    assert [a.alert.rule_id for a in sbin] == ["all"]


def test_an_unknown_scope_is_refused() -> None:
    import pytest

    with pytest.raises(ValueError, match="scope"):
        Rule.parse("x", "belief.derate.5 > 0.4", scope="everyone")
