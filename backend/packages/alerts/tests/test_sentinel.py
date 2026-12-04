from datetime import UTC, datetime, timedelta

import pytest
from stocksense_alerts.sentinel import Rule, SubjectState, alert_id_for, evaluate, evaluate_all

T0 = datetime(2026, 10, 6, 10, 0, tzinfo=UTC)


def _rule(**overrides: object) -> Rule:
    args: dict[str, object] = {"rule_id": "derate", "expression": "belief.derate.5 > 0.40"}
    args.update(overrides)
    return Rule.parse(
        str(args["rule_id"]),
        str(args["expression"]),
        cooldown=args.get("cooldown", timedelta(hours=24)),  # type: ignore[arg-type]
    )


def test_a_rule_parses_its_metric_operator_and_threshold() -> None:
    rule = Rule.parse("r", "belief.derate.5 >= 0.4")
    assert (rule.metric, rule.op, rule.threshold) == ("belief.derate.5", ">=", 0.4)


def test_a_malformed_rule_is_rejected_at_parse_time() -> None:
    with pytest.raises(ValueError, match="cannot parse"):
        Rule.parse("r", "derate is high")


def test_it_fires_once_when_the_condition_crosses_not_while_it_stays_true() -> None:
    rule = _rule()
    state = SubjectState()
    fired = []
    for step, value in enumerate([0.30, 0.45, 0.47, 0.49, 0.50]):
        state, alert = evaluate(rule, "INFY", value, T0 + timedelta(hours=step), state)
        if alert:
            fired.append(alert)
    assert len(fired) == 1
    assert fired[0].value == pytest.approx(0.45)


def test_a_cooldown_suppresses_a_quick_recross_then_allows_one_after_it() -> None:
    rule = _rule(cooldown=timedelta(hours=24))
    state, first = evaluate(rule, "INFY", 0.5, T0, SubjectState())
    state, _ = evaluate(rule, "INFY", 0.2, T0 + timedelta(hours=1), state)  # drop below
    state, second = evaluate(rule, "INFY", 0.5, T0 + timedelta(hours=2), state)  # re-cross
    assert first is not None and second is None  # inside the cooldown: suppressed
    state, _ = evaluate(rule, "INFY", 0.2, T0 + timedelta(hours=30), state)
    state, third = evaluate(rule, "INFY", 0.5, T0 + timedelta(hours=31), state)
    assert third is not None  # past the cooldown: a new crossing fires again


def test_an_alert_id_is_stable_for_the_same_rule_subject_and_time() -> None:
    assert alert_id_for("r", "INFY", T0) == alert_id_for("r", "INFY", T0)
    assert alert_id_for("r", "INFY", T0) != alert_id_for("r", "TCS", T0)


def test_evaluate_all_applies_each_rule_only_to_its_own_metric() -> None:
    rules = [_rule(), Rule.parse("other", "forecast.width80.5 > 0.1")]
    observations = {
        ("belief.derate.5", "INFY"): 0.5,
        ("belief.derate.5", "TCS"): 0.1,
        ("forecast.width80.5", "TCS"): 0.2,
    }
    states, alerts = evaluate_all(rules, observations, T0, {})
    assert {a.subject for a in alerts} == {"INFY", "TCS"}
    assert {a.rule_id for a in alerts} == {"derate", "other"}
    assert states[("derate", "TCS")].active is False


def test_causes_are_attached_to_the_alert() -> None:
    rule = _rule()
    _, alert = evaluate(rule, "INFY", 0.5, T0, SubjectState(), causes=("belief:abc",))
    assert alert is not None and alert.causes == ("belief:abc",)


def test_a_stance_change_rule_parses() -> None:
    rule = Rule.parse("r", "agent.news.stance changed")
    assert (rule.metric, rule.op) == ("agent.news.stance", "changed")
    assert rule.holds(-1.0) and not rule.holds(0.0)
