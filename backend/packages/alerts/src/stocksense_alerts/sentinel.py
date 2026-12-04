"""The Sentinel: alert rules that fire on a crossing, not on a level (PHASE-06 §6.3).

A rule is written as `metric op threshold`, for example `belief.derate.5 > 0.40`, or as
`agent.news.stance changed`, which fires once for each change of that agent's view. A level rule
fires once when its condition turns true for a subject, and not again while the condition stays
true. After it fires, a cooldown suppresses further firings for the same subject, even if the
condition crosses again. Alert ids are derived from the rule, the subject and the crossing time,
so a rerun of the same evaluation writes the same alert and creates no duplicate.
"""

from __future__ import annotations

import hashlib
import operator
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Literal

Severity = Literal["info", "warning", "critical"]
_OPS: dict[str, Callable[[float, float], bool]] = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "changed": lambda value, _: value != 0,
}
SCOPES = frozenset({"universe", "watchlist"})
CHANGED = "changed"  # an event, not a level: `agent.news.stance changed`
_CHANGE_RULE = re.compile(r"^\s*(agent\.[a-z_]+\.stance)\s+changed\s*$")
_RULE = re.compile(r"^\s*([a-z_][a-z0-9_.]*)\s*(>=|<=|>|<)\s*(-?\d+(?:\.\d+)?)\s*$")


@dataclass(frozen=True)
class Rule:
    rule_id: str
    metric: str
    op: str
    threshold: float
    severity: Severity = "warning"
    cooldown: timedelta = timedelta(hours=24)
    scope: str = "universe"  # universe or watchlist (G-15)

    @classmethod
    def parse(
        cls,
        rule_id: str,
        expression: str,
        *,
        severity: Severity = "warning",
        cooldown: timedelta = timedelta(hours=24),
        scope: str = "universe",
    ) -> Rule:
        change = _CHANGE_RULE.match(expression)
        match = _RULE.match(expression)
        if change is None and match is None:
            raise ValueError(
                f"cannot parse rule {expression!r}; expected 'metric op number' or "
                "'agent.<name>.stance changed'"
            )
        if scope not in SCOPES:
            raise ValueError(f"scope must be one of {sorted(SCOPES)}")
        if change is not None:
            return cls(rule_id, change.group(1), CHANGED, 0.0, severity, cooldown, scope)
        assert match is not None
        metric, op, threshold = match.groups()
        return cls(rule_id, metric, op, float(threshold), severity, cooldown, scope)

    def holds(self, value: float) -> bool:
        return _OPS[self.op](value, self.threshold)


@dataclass(frozen=True)
class SubjectState:
    active: bool = False  # the condition was true at the last evaluation
    last_fired: datetime | None = None


@dataclass(frozen=True)
class Alert:
    alert_id: str
    rule_id: str
    subject: str
    severity: Severity
    value: float
    fired_at: datetime
    causes: tuple[str, ...] = field(default_factory=tuple)


def alert_id_for(rule_id: str, subject: str, fired_at: datetime) -> str:
    key = f"{rule_id}|{subject}|{fired_at.isoformat()}"
    return hashlib.sha256(key.encode()).hexdigest()[:32]


def evaluate(
    rule: Rule,
    subject: str,
    value: float,
    now: datetime,
    state: SubjectState,
    causes: Sequence[str] = (),
) -> tuple[SubjectState, Alert | None]:
    """Advance one subject's state by one observation. Returns the new state and an alert only on
    a fresh crossing that is outside the cooldown."""
    holds = rule.holds(value)
    if not holds:
        return replace(state, active=False), None
    if state.active:
        return state, None  # still true: a level, not a crossing
    if state.last_fired is not None and now - state.last_fired < rule.cooldown:
        return replace(state, active=True), None  # re-crossed inside the cooldown: suppressed
    alert = Alert(
        alert_id=alert_id_for(rule.rule_id, subject, now),
        rule_id=rule.rule_id,
        subject=subject,
        severity=rule.severity,
        value=value,
        fired_at=now,
        causes=tuple(causes),
    )
    return SubjectState(active=True, last_fired=now), alert


def evaluate_all(
    rules: Sequence[Rule],
    observations: Mapping[tuple[str, str], float],
    now: datetime,
    states: Mapping[tuple[str, str], SubjectState],
    causes: Mapping[tuple[str, str], Sequence[str]] | None = None,
) -> tuple[dict[tuple[str, str], SubjectState], list[Alert]]:
    """Evaluate every rule against every observation it applies to. A rule applies to an
    observation whose metric matches its metric exactly."""
    new_states = dict(states)
    alerts: list[Alert] = []
    for rule in rules:
        for (metric, subject), value in sorted(observations.items()):
            if metric != rule.metric:
                continue
            key = (rule.rule_id, subject)
            state, alert = evaluate(
                rule,
                subject,
                value,
                now,
                states.get(key, SubjectState()),
                (causes or {}).get((metric, subject), ()),
            )
            new_states[key] = state
            if alert is not None:
                alerts.append(alert)
    return new_states, alerts
