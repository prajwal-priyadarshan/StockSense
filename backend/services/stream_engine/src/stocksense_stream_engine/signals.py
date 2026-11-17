"""Anomaly signal detection: threshold crossings on streaming features (PHASE-02 §6.5.4). Each
detected crossing maps directly onto a `market.signals` payload's fields.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SignalCrossing:
    signal_type: str
    value: float
    threshold: float
    window: str
    z_score: float | None = None


def check_volume_z_score(
    z_score: float | None, threshold: float, window: str
) -> SignalCrossing | None:
    if z_score is None or abs(z_score) < threshold:
        return None
    return SignalCrossing(
        signal_type="volume_z_score",
        value=z_score,
        threshold=threshold,
        window=window,
        z_score=z_score,
    )


def check_range_expansion(expansion: float, threshold: float, window: str) -> SignalCrossing | None:
    if expansion < threshold:
        return None
    return SignalCrossing(
        signal_type="range_expansion", value=expansion, threshold=threshold, window=window
    )
