import asyncio
import json
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

from stocksense_alerts.sentinel import Alert
from stocksense_auditor.sentinel_job import _publish_alert, belief_observations, stance_alerts


def test_belief_observations_expose_each_scenario_per_symbol_and_horizon() -> None:
    beliefs = [
        {
            "symbol": "INFY",
            "horizon": 5,
            "issue_date": date(2026, 10, 6),
            "probabilities": {"rerate": 0.2, "range": 0.3, "derate": 0.5},
        }
    ]
    observations, causes = belief_observations(beliefs)
    assert observations[("belief.derate.5", "INFY")] == 0.5
    assert causes[("belief.derate.5", "INFY")] == ["belief:INFY:5:2026-10-06"]


def test_a_derate_rule_fires_once_across_repeated_runs_on_the_same_belief() -> None:
    """The Sentinel is run after every cycle. The same belief seen again must not re-fire."""
    from stocksense_alerts.sentinel import Rule, evaluate_all

    rule = Rule.parse("derate-40", "belief.derate.5 > 0.40", cooldown=timedelta(hours=24))
    now = datetime(2026, 10, 6, 10, tzinfo=UTC)
    obs = {("belief.derate.5", "INFY"): 0.55}
    states, first = evaluate_all([rule], obs, now, {})
    _, second = evaluate_all([rule], obs, now + timedelta(minutes=5), states)
    assert len(first) == 1 and second == []


def test_publish_alert_sends_the_full_alert_on_the_alerts_channel() -> None:
    redis = AsyncMock()
    alert = Alert(
        alert_id="a1",
        rule_id="derate-40",
        subject="INFY",
        severity="warning",
        value=0.55,
        fired_at=datetime(2026, 10, 6, 10, tzinfo=UTC),
        causes=("belief:INFY:5:2026-10-06",),
    )
    asyncio.run(_publish_alert(redis, alert, "warning"))
    redis.publish.assert_awaited_once()
    channel, payload = redis.publish.await_args.args
    assert channel == "alerts"
    body = json.loads(payload)
    assert body["alert_id"] == "a1"
    assert body["causes"] == ["belief:INFY:5:2026-10-06"]


def test_publish_alert_swallows_a_redis_failure() -> None:
    """A push failure must never raise back into the Sentinel run — the alert is already durably
    written to `ledger.alerts` by the time this is called."""
    redis = AsyncMock()
    redis.publish.side_effect = ConnectionError("down")
    alert = Alert(
        alert_id="a1",
        rule_id="derate-40",
        subject="INFY",
        severity="warning",
        value=0.55,
        fired_at=datetime(2026, 10, 6, 10, tzinfo=UTC),
    )
    asyncio.run(_publish_alert(redis, alert, "warning"))  # must not raise


def test_a_stance_change_alerts_once_per_change_for_the_agent_watched() -> None:
    from stocksense_alerts.sentinel import Rule

    rule = Rule.parse("news-turns", "agent.news.stance changed")
    changes = [
        {
            "symbol": "TCS",
            "agent": "news",
            "as_of": date(2026, 12, 4),
            "stance": "negative",
            "previous": "neutral",
        },
        {
            "symbol": "TCS",
            "agent": "quant",
            "as_of": date(2026, 12, 4),
            "stance": "positive",
            "previous": "neutral",
        },
    ]
    now = datetime(2026, 12, 4, 11, tzinfo=UTC)
    first = stance_alerts([rule], changes, now)
    again = stance_alerts([rule], changes, now + timedelta(days=1))
    assert [a.subject for a in first] == ["TCS"] and first[0].value == -1.0
    assert first[0].causes[1] == "news view went from neutral to negative"
    assert again[0].alert_id == first[0].alert_id
