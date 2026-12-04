"""Run the Sentinel over the latest beliefs (PHASE-06 §6.3). Metrics are `belief.<scenario>.<h>`
for each symbol. Each rule keeps its state per symbol, so an alert fires on a crossing, and the
alert records the belief that caused it. A rule on an agent's stance fires once for each change,
and its alert id is derived from the day of the change, so running again writes nothing new.

PHASE-06 §16 (2026-10-13): a written alert is also published on the `alerts` Redis channel, for
the push gateway's `AlertRelay` to fan out over WebSocket. Publishing is best-effort — a Redis
hiccup must never stop an alert from being durably recorded in `ledger.alerts`.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from typing import Any

from stocksense_alerts.sentinel import (
    CHANGED,
    Alert,
    Rule,
    SubjectState,
    alert_id_for,
    evaluate_all,
)
from stocksense_clock import IST
from stocksense_data_access import AlertsRepository, BeliefRepository, PostgresPool, RedisClient
from stocksense_data_access.agent_reports_repo import AgentReportsRepository
from stocksense_tenancy import TenantContext

logger = logging.getLogger(__name__)
# A change older than a long weekend is not news to a rule written today.
CHANGE_FRESH = timedelta(days=4)
_STANCE_VALUE = {"positive": 1.0, "neutral": 0.0, "negative": -1.0}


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


def stance_alerts(rules: list[Rule], changes: list[dict[str, Any]], now: datetime) -> list[Alert]:
    """One alert for each rule and each change of the agent it watches."""
    alerts = []
    for rule in rules:
        for change in changes:
            if rule.metric != f"agent.{change['agent']}.stance":
                continue
            day = datetime.combine(change["as_of"], datetime.min.time(), IST)
            alerts.append(
                Alert(
                    alert_id=alert_id_for(rule.rule_id, change["symbol"], day),
                    rule_id=rule.rule_id,
                    subject=change["symbol"],
                    severity=rule.severity,
                    value=_STANCE_VALUE.get(change["stance"], 0.0),
                    fired_at=now,
                    causes=(
                        f"agent:{change['agent']}:{change['symbol']}:{change['as_of']}",
                        f"{change['agent']} view went from {change['previous']} "
                        f"to {change['stance']}",
                    ),
                )
            )
    return alerts


async def _publish_alert(redis: RedisClient, alert: Alert, severity: str) -> None:
    payload = {
        "alert_id": alert.alert_id,
        "rule_id": alert.rule_id,
        "subject": alert.subject,
        "severity": severity,
        "value": alert.value,
        "fired_at": alert.fired_at.isoformat(),
        "causes": list(alert.causes),
    }
    try:
        await redis.publish("alerts", json.dumps(payload))
    except Exception:  # noqa: BLE001 - a push failure must never fail the alert write
        logger.warning("sentinel_alert_publish_failed", extra={"alert_id": alert.alert_id})


async def run_sentinel(
    pool: PostgresPool, ctx: TenantContext, now: datetime, redis: RedisClient | None = None
) -> dict[str, int]:
    alerts_repo = AlertsRepository(pool)
    rules = [
        Rule.parse(
            r.rule_id,
            r.expression,
            severity=r.severity,  # type: ignore[arg-type]  # validated by the DB CHECK
            cooldown=timedelta(seconds=r.cooldown_seconds),
        )
        for r in await alerts_repo.enabled_rules(ctx)
    ]
    if not rules:
        return {"rules": 0, "alerts": 0}

    beliefs = await BeliefRepository(pool).latest_beliefs()
    observations, causes = belief_observations(beliefs)
    stored = await alerts_repo.states(ctx)
    states = {k: SubjectState(active=v.active, last_fired=v.last_fired) for k, v in stored.items()}

    new_states, alerts = evaluate_all(rules, observations, now, states, causes)
    watching = [r for r in rules if r.op == CHANGED]
    if watching:
        since = (now.astimezone(IST) - CHANGE_FRESH).date()
        changes = await AgentReportsRepository(pool).stance_changes(since)
        alerts += stance_alerts(watching, changes, now)
    for key, state in new_states.items():
        if states.get(key) != state:
            await alerts_repo.save_state(ctx, key[0], key[1], state.active, state.last_fired)
    severity_by_rule = {r.rule_id: r.severity for r in rules}
    written = 0
    for alert in alerts:
        severity = severity_by_rule[alert.rule_id]
        if await alerts_repo.insert_alert(
            ctx,
            alert_id=alert.alert_id,
            rule_id=alert.rule_id,
            subject=alert.subject,
            severity=severity,
            value=alert.value,
            fired_at=alert.fired_at,
            causes=list(alert.causes),
        ):
            written += 1
            if redis is not None:
                await _publish_alert(redis, alert, severity)
    return {"rules": len(rules), "alerts": written}
