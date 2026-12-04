"""Words for people in place of evidence keys and check names: no screen or answer shows a raw
key (MULTI-AGENT-PLATFORM-PLAN phase 5)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

TYPE_WORDS: Final[Mapping[str, str]] = {
    "technical.breakout_20d": "Closed above its 20-session high",
    "technical.breakdown_20d": "Closed below its 20-session low",
    "technical.cross_up": "The 20-session average crossed above the 50-session average",
    "technical.cross_down": "The 20-session average crossed below the 50-session average",
    "technical.volume_spike": "Traded far more than its usual volume",
    "technical.gap_up": "Opened well above the previous close",
    "technical.gap_down": "Opened well below the previous close",
    "technical.intraday_breakout_up": "Broke above the day's earlier range",
    "technical.intraday_breakout_down": "Broke below the day's earlier range",
    "technical.intraday_trend_up": "Rising through the session",
    "technical.intraday_trend_down": "Falling through the session",
    "technical.intraday_vwap_stretch_up": "Far above the day's average traded price",
    "technical.intraday_vwap_stretch_down": "Far below the day's average traded price",
    "technical.intraday_volume_surge": "A burst of volume during the session",
    "technical.intraday_range_expansion": "The session's range widened sharply",
    "quant.vol_regime_high": "Its own volatility rose well above normal",
    "quant.vol_regime_low": "Its own volatility fell well below normal",
}
CHECK_WORDS: Final[Mapping[str, str]] = {
    "staleness": "The data is out of date",
    "look_ahead": "Evidence is dated after the belief",
    "concentration": "One story carries most of the weight",
    "thin_sample": "Few past cases behind a signal",
    "single_source": "A claim only one outlet reported",
    "regime_mismatch": "A signal has not worked in this kind of market",
    "conflict": "Signals point opposite ways",
    "sensitivity": "One signal alone decides which way it leans",
}
ACTION_WORDS: Final[Mapping[str, str]] = {
    "downweight": "its weight was reduced",
    "widen": "the range is read wider",
    "block": "the belief is not to be acted on",
}


def _plain(name: str) -> str:
    return name.replace(".", " ").replace("_", " ")


def describe_key(key: str) -> str:
    """What "<type>:<strength>" says happened, and how strongly."""
    evidence_type, _, strength = key.partition(":")
    words = TYPE_WORDS.get(evidence_type) or _plain(evidence_type).capitalize()
    return f"{words} ({strength})" if strength else words


def describe_challenge(check: str, action: str) -> str:
    found = CHECK_WORDS.get(check) or _plain(check).capitalize()
    return f"{found}: {ACTION_WORDS.get(action, _plain(action))}"
