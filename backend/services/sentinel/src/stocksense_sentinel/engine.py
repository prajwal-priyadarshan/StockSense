"""Rule evaluation as beliefs arrive (G-13, G-17).

Rules are held per tenant and indexed by the metric they watch, so a `belief.updated` event looks
up only the rules for the three metrics it carries. The cost of an event is the number of rules on
those metrics, not the number of tenants times the number of rules (G-17). Crossing, cooldown and
dedup semantics are exactly `stocksense_alerts.sentinel.evaluate`, the same code the end-of-day
job uses, and both write the same per-subject state, so the two paths agree about what has fired.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

from stocksense_alerts.sentinel import Alert, Rule, SubjectState, evaluate


@dataclass(frozen=True)
class TenantAlert:
    tenant_id: uuid.UUID
    alert: Alert


class RuleIndex:
    """`tenant -> metric -> rules`, plus each (tenant, rule, subject) state."""

    def __init__(self) -> None:
        self._rules: dict[uuid.UUID, dict[str, list[Rule]]] = {}
        self._states: dict[tuple[uuid.UUID, str, str], SubjectState] = {}

    def replace_rules(self, tenant: uuid.UUID, rules: Iterable[Rule]) -> None:
        by_metric: dict[str, list[Rule]] = defaultdict(list)
        for rule in sorted(rules, key=lambda r: r.rule_id):
            by_metric[rule.metric].append(rule)
        self._rules[tenant] = dict(by_metric)

    def load_states(
        self, tenant: uuid.UUID, states: Mapping[tuple[str, str], SubjectState]
    ) -> None:
        for (rule_id, subject), state in states.items():
            self._states[(tenant, rule_id, subject)] = state

    def has_state(self, tenant: uuid.UUID, rule_id: str, subject: str) -> bool:
        return (tenant, rule_id, subject) in self._states

    def rule_count(self, tenant: uuid.UUID) -> int:
        return sum(len(v) for v in self._rules.get(tenant, {}).values())

    def tenants(self) -> list[uuid.UUID]:
        return sorted(self._rules)

    def on_belief(
        self,
        symbol: str,
        horizon: int,
        probabilities: Mapping[str, float],
        now: datetime,
        causes: tuple[str, ...] = (),
    ) -> tuple[list[TenantAlert], list[tuple[uuid.UUID, str, str, SubjectState]]]:
        """Evaluate every tenant's rules on this belief's three metrics. Returns the alerts that
        fired and the states that changed (so the caller persists only what moved)."""
        alerts: list[TenantAlert] = []
        changed: list[tuple[uuid.UUID, str, str, SubjectState]] = []
        for tenant in self.tenants():  # order-independent: each tenant is evaluated on its own
            by_metric = self._rules[tenant]
            for scenario in sorted(probabilities):
                metric = f"belief.{scenario}.{horizon}"
                for rule in by_metric.get(metric, ()):
                    key = (tenant, rule.rule_id, symbol)
                    before = self._states.get(key, SubjectState())
                    after, alert = evaluate(
                        rule, symbol, float(probabilities[scenario]), now, before, causes
                    )
                    if after != before:
                        self._states[key] = after
                        changed.append((tenant, rule.rule_id, symbol, after))
                    if alert is not None:
                        alerts.append(TenantAlert(tenant, alert))
        return alerts, changed


class DeliveryLimiter:
    """The alert-fatigue guard (G-19): at most the plan's alerts per hour are pushed to a
    workspace. An alert over the cap is still written to the ledger and still shows in the alert
    list, it is just not pushed or announced, and it is counted so a digest can report it. A
    counter outage never suppresses an alert: if the limit cannot be checked, it is delivered."""

    def __init__(self, quota: object) -> None:
        self._quota = quota
        self.digested: dict[uuid.UUID, int] = {}

    async def allow(self, ctx: object, tenant_id: uuid.UUID) -> bool:
        from stocksense_quotas import Dimension, QuotaExceeded

        try:
            await self._quota.consume(ctx, Dimension.ALERTS)  # type: ignore[attr-defined]
        except QuotaExceeded:
            self.digested[tenant_id] = self.digested.get(tenant_id, 0) + 1
            return False
        except Exception:  # noqa: BLE001 - fail open: an alert is worth more than the cap
            return True
        return True
