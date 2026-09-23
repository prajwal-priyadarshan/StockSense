"""Volume z-score against a time-of-day profile computed from backfilled minute bars
(PHASE-02 §6.5.3).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TimeOfDayStats:
    """Historical mean/stddev of 1-minute volume at one minute-of-session slot."""

    mean: float
    stddev: float


class VolumeProfile:
    """A per-minute-of-session volume profile, used to z-score live volume against what's
    typical for that time of day (built once from backfilled history, per PHASE-02 §6.3)."""

    def __init__(self, stats_by_minute: dict[int, TimeOfDayStats]) -> None:
        self._stats = stats_by_minute

    def z_score(self, minute_of_session: int, volume: float) -> float | None:
        """None if this minute-of-session has no historical profile yet, or has zero variance."""
        stats = self._stats.get(minute_of_session)
        if stats is None or stats.stddev == 0:
            return None
        return (volume - stats.mean) / stats.stddev

    @classmethod
    def from_history(cls, volumes_by_minute: dict[int, list[float]]) -> VolumeProfile:
        """Build a profile from historical per-minute-of-session volume observations."""
        stats = {}
        for minute, volumes in volumes_by_minute.items():
            if not volumes:
                continue
            mean = sum(volumes) / len(volumes)
            if len(volumes) > 1:
                variance = sum((v - mean) ** 2 for v in volumes) / (len(volumes) - 1)
                stddev = variance**0.5
            else:
                stddev = 0.0
            stats[minute] = TimeOfDayStats(mean=mean, stddev=stddev)
        return cls(stats)
