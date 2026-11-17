"""Global tempering tau (TRD §10): fitted on resolved beliefs by minimising mean log score.

tau scales how far evidence moves the prior. Too large and beliefs overreact to noise; too small
and real evidence is ignored. The grid search is deterministic and the smallest tau wins ties.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from stocksense_belief.engine import probabilities_from
from stocksense_belief.reliability import ResolvedBelief

# 0.00 .. 2.00. Zero is a real answer: it means the evidence has no out-of-sample value, so the
# belief collapses to the base rate. Keeping the grid away from zero would hide that.
TAU_GRID: tuple[float, ...] = tuple(round(0.05 * i, 2) for i in range(41))
DEFAULT_TAU = 1.0
MIN_RECORDS = 500  # below this the fit is noise, so the default stays in force


def mean_log_score(records: Sequence[ResolvedBelief], tau: float) -> float:
    total = 0.0
    for record in records:
        probs = probabilities_from(record.prior, record.raw, tau)
        total += -math.log(max(probs[record.realised], 1e-12))
    return total / len(records)


def fit_tempering(records: Sequence[ResolvedBelief]) -> float:
    if len(records) < MIN_RECORDS:
        return DEFAULT_TAU
    scored = [(mean_log_score(records, tau), tau) for tau in TAU_GRID]
    return min(scored)[1]
