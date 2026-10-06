"""Run the Sentinel over the latest beliefs (PHASE-06 §6.3). Metrics are `belief.<scenario>.<h>`
for each symbol. Each rule keeps its state per symbol, so an alert fires on a crossing, and the
alert records the belief that caused it."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from stocksense_alerts.sentinel import Rule, SubjectState, evaluate_all
from stocksense_data_access import AlertsRepository, BeliefRepository, PostgresPool


def belief_observations(
    beliefs: list[dict[str, Any]],
) -> tuple[dict[tuple[str, str], float], dict[tuple[str, str], list[str]]]:
    observations: dict[tuple[str, str], float] = {}
    causes: dict[tuple[str, str], list[str]] = {}
    for belief in beliefs:
        for scenario, probability in belief["probabilities"].items():
            metric = f"belief.{scenario}.{belief['horizon']}"
            key = (metric, belief["symbol"])
            observations[key] = float(probability)
            causes[key] = [f"belief:{belief['symbol']}:{belief['horizon']}:{belief['issue_date']}"]
    return observations, causes


async def run_sentinel(pool: PostgresPool, now: datetime) -> dict[str, int]:
    alerts_repo = AlertsRepository(pool)
    rules = [
        Rule.parse(
            r.rule_id,
            r.expression,
            severity=r.severity,  # type: ignore[arg-type]  # validated by the DB CHECK
            cooldown=timedelta(seconds=r.cooldown_seconds),
        )
        for r in await alerts_repo.enabled_rules()
    ]
    if not rules:
        return {"rules": 0, "alerts": 0}

    beliefs = await BeliefRepository(pool).latest_beliefs()
    observations, causes = belief_observations(beliefs)
    stored = await alerts_repo.states()
    states = {k: SubjectState(active=v.active, last_fired=v.last_fired) for k, v in stored.items()}

    new_states, alerts = evaluate_all(rules, observations, now, states, causes)
    for key, state in new_states.items():
        if states.get(key) != state:
            await alerts_repo.save_state(key[0], key[1], state.active, state.last_fired)
    severity_by_rule = {r.rule_id: r.severity for r in rules}
    written = 0
    for alert in alerts:
        if await alerts_repo.insert_alert(
            alert_id=alert.alert_id,
            rule_id=alert.rule_id,
            subject=alert.subject,
            severity=severity_by_rule[alert.rule_id],
            value=alert.value,
            fired_at=alert.fired_at,
            causes=list(alert.causes),
        ):
            written += 1
    return {"rules": len(rules), "alerts": written}
