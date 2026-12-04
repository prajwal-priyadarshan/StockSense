"""The market's current regime: calm or volatile (B12, PHASE-03 §6.4).

The market series is the equal-weighted daily log return of the universe, so no index history is
needed. A two-state Gaussian HMM is fitted on (return, 20-session realised volatility), both in
percent, using only sessions up to the day asked about, and read with the forward filter, so the
answer for a day never depends on later data. Two states because the states are ordered by
volatility alone: a middle state could not honestly be called "trending".

The states are relative to the history fitted, not to a fixed level of volatility. On the first
14 months of data the quiet state averaged about 10 percent a year and the other about 18 percent,
which is why it is called "volatile" and not "stressed".
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
from stocksense_domain import JUMP_THRESHOLD

from stocksense_quant.regime import filter_regime_probs, fit_regime_model

VOL_WINDOW = 20
MIN_SESSIONS = 120  # fewer feature rows than this cannot separate two regimes
MIN_SYMBOLS = 10  # a "market" return from fewer stocks than this is not one


@dataclass(frozen=True)
class MarketRegime:
    label: str  # "calm" or "volatile", relative to the history fitted
    probability: float  # filtered probability of that label on `as_of`
    as_of: date
    sessions: int  # feature rows the model was fitted on
    annualised_vol: float  # the latest 20-session realised volatility, annualised


def market_returns(
    closes: Mapping[str, Mapping[date, float]], as_of: date
) -> list[tuple[date, float]]:
    """Equal-weighted log return per session up to `as_of`, over the symbols that have both that
    session's close and the previous session's."""
    sessions = sorted({d for by_date in closes.values() for d in by_date if d <= as_of})
    out: list[tuple[date, float]] = []
    for previous, day in zip(sessions, sessions[1:], strict=False):
        returns = [
            math.log(by_date[day] / by_date[previous])
            for _, by_date in sorted(closes.items())
            if day in by_date
            and previous in by_date
            and by_date[previous] > 0
            # A step this big is an unadjusted split or bonus, not the market moving.
            and abs(by_date[day] / by_date[previous] - 1.0) < JUMP_THRESHOLD
        ]
        if len(returns) >= MIN_SYMBOLS:
            out.append((day, sum(returns) / len(returns)))
    return out


def _fitted(
    closes: Mapping[str, Mapping[date, float]], as_of: date
) -> tuple[list[date], list[list[float]], np.ndarray[Any, np.dtype[np.float64]]] | None:
    """The sessions, their features and the filtered state probabilities, fitted on data up to
    `as_of`; None with too little history."""
    series = market_returns(closes, as_of)
    days: list[date] = []
    features: list[list[float]] = []
    for t in range(VOL_WINDOW - 1, len(series)):
        window = [r for _, r in series[t - VOL_WINDOW + 1 : t + 1]]
        mean = sum(window) / len(window)
        vol = math.sqrt(sum((r - mean) ** 2 for r in window) / (len(window) - 1))
        days.append(series[t][0])
        features.append([series[t][1] * 100.0, vol * 100.0])
    if len(features) < MIN_SESSIONS:
        return None
    model = fit_regime_model(features, n_states=2, seed=0)
    return days, features, filter_regime_probs(model, features)


LABELS = ("calm", "volatile")  # states are ordered by ascending volatility


def regime_history(closes: Mapping[str, Mapping[date, float]], as_of: date) -> dict[date, str]:
    """Each session's regime as read by a model fitted on data up to `as_of`. Empty with too
    little history."""
    fitted = _fitted(closes, as_of)
    if fitted is None:
        return {}
    days, _, probs = fitted
    return {day: LABELS[int(row.argmax())] for day, row in zip(days, probs, strict=True)}


def current_regime(closes: Mapping[str, Mapping[date, float]], as_of: date) -> MarketRegime | None:
    """The regime on the last session at or before `as_of`, or None with too little history."""
    fitted = _fitted(closes, as_of)
    if fitted is None:
        return None
    days, features, probs = fitted
    latest = probs[-1]
    state = int(latest.argmax())
    return MarketRegime(
        label=LABELS[state],
        probability=float(latest[state]),
        as_of=days[-1],
        sessions=len(features),
        annualised_vol=features[-1][1] / 100.0 * math.sqrt(252.0),
    )
