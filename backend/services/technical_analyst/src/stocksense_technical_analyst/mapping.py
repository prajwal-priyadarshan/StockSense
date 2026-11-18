"""Which evidence a market signal becomes, as a table (E-20).

The mapping is data, not branching code: to change what a signal means, change a row. Each row
names the signal, the evidence type it produces, how to read its direction from the signal's value,
and the magnitude at which it counts as `strong` rather than `weak`.

Evidence is deterministic: the id is a digest of the symbol, the session, the evidence key and the
minute, so a redelivered signal is the same piece of evidence and a replay produces the same ids.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, datetime

from stocksense_belief.evidence import EVIDENCE_TYPES

CLUSTER_FAMILY = "intraday_price_action"  # intraday signals about one symbol-day are one story


@dataclass(frozen=True)
class SignalRule:
    signal_type: str
    up: str | None  # evidence type for a positive value (None: ignore positive)
    down: str | None  # evidence type for a negative value (None: ignore negative)
    strong_at: float  # |value| (or |z|) at or above this is `strong`
    use_z: bool = False  # read the magnitude from z_score instead of value


RULES: tuple[SignalRule, ...] = (
    # value is the close; the level it broke is `threshold`, so the move is read as a fraction of it
    SignalRule("breakout_up", "technical.intraday_breakout_up", None, 0.005),
    SignalRule("breakout_down", None, "technical.intraday_breakout_down", 0.005),
    SignalRule("trend_state", "technical.intraday_trend_up", "technical.intraday_trend_down", 99.0),
    SignalRule(
        "vwap_deviation_extreme",
        "technical.intraday_vwap_stretch_up",
        "technical.intraday_vwap_stretch_down",
        0.02,
    ),
    SignalRule("volume_z_score", "technical.intraday_volume_surge", None, 4.0, use_z=True),
    SignalRule("range_expansion", "technical.intraday_range_expansion", None, 3.0),
)
_BY_SIGNAL = {r.signal_type: r for r in RULES}


@dataclass(frozen=True)
class MappedEvidence:
    evidence_id: str
    evidence_key: str
    evidence_type: str
    strength: str
    cluster_id: str
    half_life_sessions: float


def evidence_for(
    signal_type: str,
    value: float,
    threshold: float,
    z_score: float | None,
    *,
    symbol: str,
    session: date,
    at: datetime,
) -> MappedEvidence | None:
    """The evidence a signal means, or None when the table has no row or the direction is ignored."""
    rule = _BY_SIGNAL.get(signal_type)
    if rule is None:
        return None
    signed = z_score if rule.use_z and z_score is not None else value
    evidence_type = rule.up if signed > 0 else rule.down if signed < 0 else None
    if evidence_type is None or evidence_type not in EVIDENCE_TYPES:
        return None
    if signal_type in {"breakout_up", "breakout_down"}:
        magnitude = abs(value - threshold) / abs(threshold) if threshold else 0.0
    else:
        magnitude = abs(signed)
    strength = "strong" if magnitude >= rule.strong_at else "weak"
    key = f"{evidence_type}:{strength}"
    minute = at.replace(second=0, microsecond=0).isoformat()
    evidence_id = hashlib.sha256(
        f"{symbol}|{session.isoformat()}|{key}|{minute}".encode()
    ).hexdigest()[:32]
    return MappedEvidence(
        evidence_id=evidence_id,
        evidence_key=key,
        evidence_type=evidence_type,
        strength=strength,
        cluster_id=f"{symbol}|{session.isoformat()}|{CLUSTER_FAMILY}",
        half_life_sessions=EVIDENCE_TYPES[evidence_type].half_life_sessions,
    )
