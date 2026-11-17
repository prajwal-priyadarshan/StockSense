"""Likelihood-ratio tables per evidence key, horizon and scenario (PHASE-04 §6.2).

For each key k and horizon h, LR_{k,s} = P(scenario s | key k fired) / P(scenario s), where the
base rates P(s) come from every labelled session. The conditional frequency is shrunk toward the
base rate with `alpha` pseudo-observations, so a key that fires rarely stays close to LR = 1.
A key with fewer than `min_obs` observations gets LR = 1 and carries no information.

Labels come from the caller and must be known at fit time (the outcome matured on or before the
fit cutoff), otherwise the table leaks the future it is used to predict.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date

from stocksense_domain import Scenario

ALPHA = 20.0  # pseudo-observations pulling a key's frequencies toward the base rate
MIN_OBS = 30  # below this a key is ignored (LR = 1)


@dataclass(frozen=True)
class LabelledSession:
    """Keys that fired on one session, the horizon, and the scenario that session realised."""

    keys: tuple[str, ...]
    horizon: int
    label: Scenario


@dataclass(frozen=True)
class LRTable:
    version: str
    fitted_through: date
    base_rates: Mapping[int, Mapping[Scenario, float]]
    base_n: Mapping[int, int] = field(default_factory=dict)
    lr: Mapping[tuple[str, int], Mapping[Scenario, float]] = field(default_factory=dict)
    n_obs: Mapping[tuple[str, int], int] = field(default_factory=dict)

    def likelihood_ratios(self, key: str, horizon: int) -> Mapping[Scenario, float]:
        """LR per scenario; exactly 1.0 everywhere when the key is unknown or under-sampled."""
        found = self.lr.get((key, horizon))
        if found is None:
            return {s: 1.0 for s in Scenario}
        return found

    def observations(self, key: str, horizon: int) -> int:
        return self.n_obs.get((key, horizon), 0)


def fit_lr_table(
    sessions: Iterable[LabelledSession],
    *,
    version: str,
    fitted_through: date,
    alpha: float = ALPHA,
    min_obs: int = MIN_OBS,
) -> LRTable:
    base_counts: dict[int, Counter[Scenario]] = {}
    key_counts: dict[tuple[str, int], Counter[Scenario]] = {}
    for session in sessions:
        base_counts.setdefault(session.horizon, Counter())[session.label] += 1
        for key in session.keys:
            key_counts.setdefault((key, session.horizon), Counter())[session.label] += 1

    # Laplace-smoothed base rates: a scenario that never occurred in the sample keeps a small
    # positive prior, so likelihood ratios against it stay defined.
    base_rates: dict[int, dict[Scenario, float]] = {}
    for (
        horizon,
        counts,
    ) in base_counts.items():  # order-independent: per-horizon values, no cross-key sum
        total = sum(counts.values()) + len(Scenario)
        base_rates[horizon] = {s: (counts[s] + 1) / total for s in Scenario}

    lr: dict[tuple[str, int], dict[Scenario, float]] = {}
    n_obs: dict[tuple[str, int], int] = {}
    for (key, horizon), counts in sorted(key_counts.items()):
        n = sum(counts.values())
        n_obs[(key, horizon)] = n
        if n < min_obs:
            continue
        prior = base_rates[horizon]
        lr[(key, horizon)] = {
            s: ((counts[s] + alpha * prior[s]) / (n + alpha)) / prior[s] for s in Scenario
        }
    return LRTable(
        version=version,
        fitted_through=fitted_through,
        base_rates=base_rates,
        base_n={
            h: sum(counts.values()) for h, counts in base_counts.items()
        },  # order-independent: per-horizon values, no cross-key sum
        lr=lr,
        n_obs=n_obs,
    )
