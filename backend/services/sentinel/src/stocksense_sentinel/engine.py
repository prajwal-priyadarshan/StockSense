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
from datetime import datetime, timedelta

from stocksense_alerts.sentinel import Alert, Rule, SubjectState, evaluate


@dataclass(frozen=True)
class TenantAlert:
    tenant_id: uuid.UUID
    alert: Alert


SHIFT_WINDOW = timedelta(minutes=15)


def driver_metric(key: str, horizon: int) -> str:
    """The metric name for an evidence driver, e.g. `belief.driver.quant.vol_regime_high_weak.5`.
    A rule's metric allows only letters, digits, dots and underscores, so the key's colon becomes
    an underscore."""
    return f"belief.driver.{key.replace(':', '_')}.{horizon}"


class RuleIndex:
    """`tenant -> metric -> rules`, plus each (tenant, rule, subject) state.

    Metrics a rule can watch, all per symbol and horizon `h`:

    * `belief.rerate.h`, `belief.range.h`, `belief.derate.h`: a scenario's probability
    * `belief.lead.h`: the leading scenario's probability
    * `belief.shift.h`: the largest move of any scenario over the last 15 minutes
    * `belief.no_edge.h`: 1 when the belief has no edge, else 0 (so `> 0.5` fires on the flip)
    * `belief.driver.<key>.h`: the weight of an evidence driver, key with `:` as `_`
    """

    def __init__(self) -> None:
        self._rules: dict[uuid.UUID, dict[str, list[Rule]]] = {}
        self._states: dict[tuple[uuid.UUID, str, str], SubjectState] = {}
        self._scopes: dict[uuid.UUID, dict[str, frozenset[str]]] = {}
        self._history: dict[tuple[str, int], list[tuple[datetime, dict[str, float]]]] = {}

    def set_scopes(
        self, tenant: uuid.UUID, *, watchlist: Iterable[str], holdings: Iterable[str]
    ) -> None:
        """The symbols a workspace's `watchlist` and `holdings` rules apply to. A rule with one of
        those scopes does not fire for any other symbol (G-15)."""
        self._scopes[tenant] = {
            "watchlist": frozenset(watchlist),
            "holdings": frozenset(holdings),
        }

    def _in_scope(self, tenant: uuid.UUID, rule: Rule, symbol: str) -> bool:
        if rule.scope == "universe":
            return True
        return symbol in self._scopes.get(tenant, {}).get(rule.scope, frozenset())

    def _shift(
        self, symbol: str, horizon: int, probabilities: Mapping[str, float], now: datetime
    ) -> float:
        """Largest move of any scenario against the oldest sample inside the window; 0 with no
        older sample. Keeps just enough history, one sample at or before the window start."""
        samples = self._history.setdefault((symbol, horizon), [])
        baseline = next((p for t, p in samples if now - t <= SHIFT_WINDOW), None)
        shift = (
            max(abs(probabilities[k] - baseline.get(k, probabilities[k])) for k in probabilities)
            if baseline is not None
            else 0.0
        )
        if not samples or samples[-1][0] < now:
            samples.append((now, dict(probabilities)))
        while len(samples) > 1 and now - samples[1][0] > SHIFT_WINDOW:
            samples.pop(0)
        return shift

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
        *,
        no_edge: bool = False,
        top_keys: Iterable[tuple[str, float]] = (),
    ) -> tuple[list[TenantAlert], list[tuple[uuid.UUID, str, str, SubjectState]]]:
        """Evaluate every tenant's rules on this belief's three metrics. Returns the alerts that
        fired and the states that changed (so the caller persists only what moved)."""
        alerts: list[TenantAlert] = []
        changed: list[tuple[uuid.UUID, str, str, SubjectState]] = []
        observations: dict[str, float] = {
            f"belief.{scenario}.{horizon}": float(probabilities[scenario])
            for scenario in sorted(probabilities)
        }
        observations[f"belief.lead.{horizon}"] = max(float(v) for v in probabilities.values())
        observations[f"belief.no_edge.{horizon}"] = 1.0 if no_edge else 0.0
        observations[f"belief.shift.{horizon}"] = self._shift(symbol, horizon, probabilities, now)
        for key, weight in top_keys:
            observations[driver_metric(key, horizon)] = float(weight)
        for tenant in self.tenants():  # order-independent: each tenant is evaluated on its own
            by_metric = self._rules[tenant]
            for metric in sorted(observations):
                for rule in by_metric.get(metric, ()):
                    if not self._in_scope(tenant, rule, symbol):
                        continue
                    state_key = (tenant, rule.rule_id, symbol)
                    before = self._states.get(state_key, SubjectState())
                    after, alert = evaluate(rule, symbol, observations[metric], now, before, causes)
                    if after != before:
                        self._states[state_key] = after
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
