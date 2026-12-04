"""The belief update rule (ARCHITECTURE §6.2, TRD §10 steps 1-2).

    L_k = log prior_k + tau * sum_i omega_i * log LR_{key_i, k}
    p   = softmax(L)

with omega_i = reliability(source_i) * gamma(cluster_i) * decay(age_i, half_life_i), where
gamma = 1 / sqrt(cluster size) and decay = 0.5 ** (age / half_life).

Items are summed in a fixed order, (age, key, cluster, source), so the same evidence always
produces bit-identical beliefs. The raw sums are returned untempered (tau = 1) so that tau can
be refitted and reliability counterfactuals recomputed without re-running the evidence.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from stocksense_domain import Scenario

from stocksense_belief.lr import LRTable


@dataclass(frozen=True)
class WeightedEvidence:
    key: str  # "<evidence_type>:<strength>"
    source: str
    cluster_id: str
    age_sessions: int
    half_life_sessions: float
    reliability: float = 1.0
    # What the Skeptic has left of the item, apart from trust. Already part of `reliability`.
    skeptic_factor: float = 1.0


@dataclass(frozen=True)
class BeliefResult:
    horizon: int
    tau: float
    prior: Mapping[Scenario, float]
    raw: Mapping[Scenario, float]  # untempered sum of omega * log LR, all sources
    raw_by_source: Mapping[str, Mapping[Scenario, float]]
    probabilities: Mapping[Scenario, float]
    total_weight: float
    weights: Mapping[str, float]  # omega per evidence key, summed over items with that key
    # Each source's contribution as it would be at full trust: what its track record is fitted
    # from, so that a weight does not feed on itself.
    unit_raw_by_source: Mapping[str, Mapping[Scenario, float]] = field(default_factory=dict)

    def top_keys(self, n: int = 3) -> list[tuple[str, float]]:
        """Evidence keys ranked by effective weight: the items that moved this belief most."""
        ranked = sorted(self.weights.items(), key=lambda kv: (-kv[1], kv[0]))
        return [(key, round(weight, 4)) for key, weight in ranked[:n]]


def softmax(log_scores: Mapping[Scenario, float]) -> dict[Scenario, float]:
    peak = max(log_scores.values())
    exps = {
        s: math.exp(v - peak) for s, v in log_scores.items()
    }  # order-independent: built in Scenario order
    total = sum(exps.values())
    return {s: exps[s] / total for s in Scenario}


def probabilities_from(
    prior: Mapping[Scenario, float], raw: Mapping[Scenario, float], tau: float
) -> dict[Scenario, float]:
    return softmax({s: math.log(prior[s]) + tau * raw[s] for s in Scenario})


def compute_belief(
    items: Sequence[WeightedEvidence],
    lr: LRTable,
    horizon: int,
    *,
    tau: float = 1.0,
) -> BeliefResult:
    if tau < 0:
        raise ValueError("tau must be non-negative")
    prior = dict(lr.base_rates[horizon])
    cluster_sizes = Counter(item.cluster_id for item in items)
    ordered = sorted(items, key=lambda i: (i.age_sessions, i.key, i.cluster_id, i.source))

    raw: dict[Scenario, float] = {s: 0.0 for s in Scenario}
    raw_by_source: dict[str, dict[Scenario, float]] = {}
    unit_by_source: dict[str, dict[Scenario, float]] = {}
    weights: Counter[str] = Counter()
    total_weight = 0.0
    for item in ordered:
        gamma = 1.0 / math.sqrt(cluster_sizes[item.cluster_id])
        decay = 0.5 ** (item.age_sessions / item.half_life_sessions)
        omega = item.reliability * gamma * decay
        total_weight += omega
        weights[item.key] += omega
        ratios = lr.likelihood_ratios(item.key, horizon)
        source_raw = raw_by_source.setdefault(item.source, {s: 0.0 for s in Scenario})
        unit = item.skeptic_factor * gamma * decay
        source_unit = unit_by_source.setdefault(item.source, {s: 0.0 for s in Scenario})
        for s in Scenario:
            source_unit[s] += unit * math.log(ratios[s])
            term = omega * math.log(ratios[s])
            raw[s] += term
            source_raw[s] += term

    return BeliefResult(
        horizon=horizon,
        tau=tau,
        prior=prior,
        raw=raw,
        raw_by_source=raw_by_source,
        probabilities=probabilities_from(prior, raw, tau),
        total_weight=total_weight,
        weights=dict(weights),
        unit_raw_by_source=unit_by_source,
    )
