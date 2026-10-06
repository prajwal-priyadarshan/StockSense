from datetime import UTC, date, datetime, timedelta

from stocksense_auditor.sentinel_job import belief_observations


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
