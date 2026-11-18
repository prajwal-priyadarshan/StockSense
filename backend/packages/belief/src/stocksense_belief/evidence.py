"""Evidence types and the deterministic producers that turn daily bars into transition events
(PHASE-04 §6.1 and §6.3).

Producers emit an event only when a state changes (a breakout starts, a volatility regime is
entered, a moving-average cross happens). A persistent state would otherwise be re-counted every
session and its weight would grow without bound. Every producer reads only the bars up to the
session it is given, so an event at session t never depends on data after t.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

LOOKBACK_BREAKOUT: Final = 20
MIN_HISTORY: Final = 130  # the 120-session volatility baseline needs this much history


@dataclass(frozen=True)
class EvidenceTypeSpec:
    source: str  # "technical" or "quant"; flow evidence joins here once its source is verified
    half_life_sessions: float  # PHASE-04 §6.4: decay of an item's influence


EVIDENCE_TYPES: dict[str, EvidenceTypeSpec] = {
    "technical.breakout_20d": EvidenceTypeSpec("technical", 3.0),
    "technical.breakdown_20d": EvidenceTypeSpec("technical", 3.0),
    "technical.cross_up": EvidenceTypeSpec("technical", 10.0),
    "technical.cross_down": EvidenceTypeSpec("technical", 10.0),
    "technical.volume_spike": EvidenceTypeSpec("technical", 2.0),
    "technical.gap_up": EvidenceTypeSpec("technical", 1.0),
    "technical.gap_down": EvidenceTypeSpec("technical", 1.0),
    "quant.vol_regime_high": EvidenceTypeSpec("quant", 10.0),
    "quant.vol_regime_low": EvidenceTypeSpec("quant", 10.0),
    # Intraday price structure, from the stream engine's market.signals via the Technical Analyst
    # (E-20). Half-lives are in sessions, so half a session. No likelihood ratios are fitted for
    # these yet (that needs several recorded sessions), so until then they are visible evidence
    # that moves no belief: an unfitted key is neutral, LR = 1.
    "technical.intraday_breakout_up": EvidenceTypeSpec("technical", 0.5),
    "technical.intraday_breakout_down": EvidenceTypeSpec("technical", 0.5),
    "technical.intraday_trend_up": EvidenceTypeSpec("technical", 0.5),
    "technical.intraday_trend_down": EvidenceTypeSpec("technical", 0.5),
    "technical.intraday_vwap_stretch_up": EvidenceTypeSpec("technical", 0.5),
    "technical.intraday_vwap_stretch_down": EvidenceTypeSpec("technical", 0.5),
    "technical.intraday_volume_surge": EvidenceTypeSpec("technical", 0.5),
    "technical.intraday_range_expansion": EvidenceTypeSpec("technical", 0.5),
}


@dataclass(frozen=True)
class EvidenceEvent:
    """One transition event on a session. `key` is what likelihood ratios are keyed by."""

    evidence_type: str
    strength: str  # "weak" or "strong"
    family: str  # the underlying cause; same-family events on one session form a cluster

    @property
    def key(self) -> str:
        return f"{self.evidence_type}:{self.strength}"

    @property
    def source(self) -> str:
        return EVIDENCE_TYPES[self.evidence_type].source

    @property
    def half_life_sessions(self) -> float:
        return EVIDENCE_TYPES[self.evidence_type].half_life_sessions


def _sma(values: Sequence[float], end: int, window: int) -> float:
    """Simple average of `values[end - window + 1 : end + 1]`."""
    return sum(values[end - window + 1 : end + 1]) / window


def _log_returns(closes: Sequence[float], end: int) -> list[float]:
    return [math.log(closes[i] / closes[i - 1]) for i in range(1, end + 1)]


def _vol_regime(closes: Sequence[float], t: int) -> tuple[str, str] | None:
    """(state, strength) at session t, or None when the regime is normal.

    The regime compares 20-session realised volatility to the trailing 120-session volatility.
    """
    rets = _log_returns(closes, t)
    recent = rets[-20:]
    long_run = rets[-120:]
    mean_recent = sum(recent) / len(recent)
    realised = math.sqrt(sum((r - mean_recent) ** 2 for r in recent) / (len(recent) - 1))
    baseline = math.sqrt(sum(r * r for r in long_run) / len(long_run))
    if baseline == 0.0:
        return None
    ratio = realised / baseline
    if ratio >= 1.5:
        return ("high", "strong")
    if ratio >= 1.2:
        return ("high", "weak")
    if ratio <= 0.7:
        return ("low", "strong")
    if ratio <= 0.85:
        return ("low", "weak")
    return None


def _breakout_state(closes: Sequence[float], t: int) -> tuple[str, str] | None:
    prior_high = max(closes[t - LOOKBACK_BREAKOUT : t])
    prior_low = min(closes[t - LOOKBACK_BREAKOUT : t])
    if closes[t] > prior_high:
        return ("up", "strong" if closes[t] >= prior_high * 1.01 else "weak")
    if closes[t] < prior_low:
        return ("down", "strong" if closes[t] <= prior_low * 0.99 else "weak")
    return None


def events_on_session(
    closes: Sequence[float],
    opens: Sequence[float],
    volumes: Sequence[float],
    t: int,
) -> list[EvidenceEvent]:
    """Transition events that fire on session `t`, from `closes[: t + 1]` and the matching
    opens and volumes. Returns [] before MIN_HISTORY sessions of history."""
    if t < MIN_HISTORY:
        return []
    events: list[EvidenceEvent] = []

    # Breakouts: first session of a new 20-session high or low. Only a change of direction is an
    # event; strength is read on the session the move starts.
    now = _breakout_state(closes, t)
    before = _breakout_state(closes, t - 1)
    if now is not None and (before is None or before[0] != now[0]):
        direction, strength = now
        name = "breakout_20d" if direction == "up" else "breakdown_20d"
        events.append(EvidenceEvent(f"technical.{name}", strength, "price_action"))

    # Moving-average crossover of SMA20 over SMA50.
    gap_now = _sma(closes, t, 20) - _sma(closes, t, 50)
    gap_before = _sma(closes, t - 1, 20) - _sma(closes, t - 1, 50)
    if gap_now * gap_before < 0:
        strong = abs(gap_now) >= 0.02 * _sma(closes, t, 50)
        name = "cross_up" if gap_now > 0 else "cross_down"
        events.append(
            EvidenceEvent(f"technical.{name}", "strong" if strong else "weak", "price_action")
        )

    # Volume spike against the trailing 20-session average.
    average_volume = sum(volumes[t - 20 : t]) / 20
    if average_volume > 0:
        ratio = volumes[t] / average_volume
        if ratio >= 1.5:
            strength = "strong" if ratio >= 2.0 else "weak"
            events.append(EvidenceEvent("technical.volume_spike", strength, "volume"))

    # Opening gap against the previous close.
    gap = opens[t] / closes[t - 1] - 1.0
    if abs(gap) >= 0.01:
        strength = "strong" if abs(gap) >= 0.02 else "weak"
        name = "gap_up" if gap > 0 else "gap_down"
        events.append(EvidenceEvent(f"technical.{name}", strength, "price_action"))

    # Volatility regime: fire on entering a regime, not on staying in one or changing strength.
    regime_now = _vol_regime(closes, t)
    regime_before = _vol_regime(closes, t - 1)
    if regime_now is not None and (regime_before is None or regime_before[0] != regime_now[0]):
        state, strength = regime_now
        name = "vol_regime_high" if state == "high" else "vol_regime_low"
        events.append(EvidenceEvent(f"quant.{name}", strength, "volatility"))

    return events
