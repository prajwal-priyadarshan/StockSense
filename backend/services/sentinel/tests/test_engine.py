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
