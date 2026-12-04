"""What the price-based agents share: the bars up to the day, and the events the belief engine's
own producers find in them, so an agent and a belief never disagree about what happened."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from stocksense_belief.evidence import MIN_HISTORY, events_on_session
from stocksense_domain import latest_price_jump

from stocksense_agents.base import AnalysisContext, DailySeries, EvidenceItem, SourceRef

LOOKBACK_SESSIONS: Final = 30
# Evidence older than three half-lives carries under an eighth of its weight.
HALF_LIVES_SHOWN: Final = 3.0

DESCRIPTIONS: Final[Mapping[str, tuple[str, int]]] = {
    "technical.breakout_20d": ("Closed above its 20-session high", 1),
    "technical.breakdown_20d": ("Closed below its 20-session low", -1),
    "technical.cross_up": ("The 20-session average crossed above the 50-session average", 1),
    "technical.cross_down": ("The 20-session average crossed below the 50-session average", -1),
    "technical.volume_spike": ("Traded far more than its usual volume", 0),
    "technical.gap_up": ("Opened well above the previous close", 1),
    "technical.gap_down": ("Opened well below the previous close", -1),
    "quant.vol_regime_high": ("Its own volatility rose well above normal", 0),
    "quant.vol_regime_low": ("Its own volatility fell well below normal", 0),
}


def usable_series(context: AnalysisContext) -> DailySeries | str:
    """The bars up to the day asked about, or the sentence saying why they cannot be used."""
    series = context.series.up_to(context.as_of)
    if len(series.closes) <= MIN_HISTORY:
        return f"only {len(series.closes)} sessions of history; {MIN_HISTORY + 1} are needed"
    jump = latest_price_jump(series.dates, series.closes)
    if jump is not None:
        return jump.describe()
    return series


def price_evidence(symbol: str, series: DailySeries, source: str) -> tuple[EvidenceItem, ...]:
    """Events from one source over the recent sessions, newest first, while they still count."""
    last = len(series.closes) - 1
    items: list[EvidenceItem] = []
    for t in range(last, max(MIN_HISTORY, last - LOOKBACK_SESSIONS) - 1, -1):
        for event in events_on_session(series.closes, series.opens, series.volumes, t):
            age = last - t
            if event.source != source or age > HALF_LIVES_SHOWN * event.half_life_sessions:
                continue
            description, direction = DESCRIPTIONS[event.evidence_type]
            day = series.dates[t]
            items.append(
                EvidenceItem(
                    evidence_key=event.key,
                    description=description,
                    direction=direction,
                    strength="strong" if event.strength == "strong" else "weak",
                    half_life_sessions=event.half_life_sessions,
                    day=day,
                    age_sessions=age,
                    sources=(
                        SourceRef(
                            "bar",
                            f"{symbol}|{day.isoformat()}",
                            f"open {series.opens[t]:.2f}, close {series.closes[t]:.2f}, "
                            f"volume {series.volumes[t]:.0f}",
                        ),
                    ),
                )
            )
    return tuple(items)
