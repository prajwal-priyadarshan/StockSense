"""Reliability weights per evidence source (PHASE-04 §6.5, TRD §10).

For every resolved belief, a source's contribution is the change in log score from including its
evidence: gain = logscore(without source) - logscore(with source). Gains are averaged and shrunk
toward zero with `kappa` pseudo-observations, so a source with little history keeps weight near
its prior. The weight is clipped to [0, MAX_WEIGHT].
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from stocksense_domain import Scenario

from stocksense_belief.engine import probabilities_from

KAPPA = 50.0  # shrinkage strength: pseudo-observations of zero gain
GAIN_SCALE = 10.0  # maps shrunk nats-per-forecast onto the weight scale
MAX_WEIGHT = 1.5


@dataclass(frozen=True)
class ResolvedBelief:
    realised: Scenario
    prior: Mapping[Scenario, float]
    raw: Mapping[Scenario, float]
    raw_by_source: Mapping[str, Mapping[Scenario, float]]
    tau: float
    # Contributions at full trust. Beliefs stored before they were recorded have none, and are
    # judged on the weighted contributions as before.
    unit_by_source: Mapping[str, Mapping[Scenario, float]] = field(default_factory=dict)


def _log_score(probs: Mapping[Scenario, float], realised: Scenario) -> float:
    return -math.log(max(probs[realised], 1e-12))


def source_gains(records: Sequence[ResolvedBelief], source: str) -> list[float]:
    """Per-belief log-score gain from one source. Positive means the source helped."""
    gains: list[float] = []
    for record in records:
        raw_src = record.raw_by_source.get(source)
        if raw_src is None:
            gains.append(0.0)
            continue
        raw_without = {s: record.raw[s] - raw_src[s] for s in Scenario}
        unit = record.unit_by_source.get(source)
        raw_with = {s: raw_without[s] + unit[s] for s in Scenario} if unit else record.raw
        with_probs = probabilities_from(record.prior, raw_with, record.tau)
        without_probs = probabilities_from(record.prior, raw_without, record.tau)
        gains.append(
            _log_score(without_probs, record.realised) - _log_score(with_probs, record.realised)
        )
    return gains


def reliability_weights(
    records: Sequence[ResolvedBelief],
    sources: Iterable[str],
    *,
    prior_weight: Mapping[str, float] | None = None,
    kappa: float = KAPPA,
) -> dict[str, float]:
    weights: dict[str, float] = {}
    for source in sorted(set(sources)):
        base = (prior_weight or {}).get(source, 1.0)
        gains = source_gains(records, source)
        n = len(gains)
        mean_gain = sum(gains) / n if n else 0.0
        shrunk = (n / (n + kappa)) * mean_gain
        weights[source] = min(MAX_WEIGHT, max(0.0, base * (1.0 + GAIN_SCALE * shrunk)))
    return weights
