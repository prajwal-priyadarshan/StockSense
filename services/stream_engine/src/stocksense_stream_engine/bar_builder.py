"""Per-symbol bar builder: aggregates ticks into fixed-interval bars, closing by event time
(PHASE-02 §6.5.1-2) — never by wall-clock polling, so the exact same code drives both live
ingestion and replay.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from stocksense_domain import Bar, Symbol

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _bucket_start(at: datetime, interval: timedelta) -> datetime:
    elapsed = at - _EPOCH
    buckets = elapsed // interval
    return _EPOCH + buckets * interval


@dataclass
class _OpenBar:
    bar_start: datetime
    bar_end: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int = 0
    trades: int = 0
    _vwap_numerator: float = field(default=0.0, repr=False)

    def add_tick(self, price: float, qty: int) -> None:
        self.high = max(self.high, price)
        self.low = min(self.low, price)
        self.close = price
        self.volume += qty
        self.trades += 1
        self._vwap_numerator += price * qty

    @property
    def vwap(self) -> float | None:
        return self._vwap_numerator / self.volume if self.volume > 0 else None

    def to_bar(self, symbol: Symbol, *, is_final: bool) -> Bar:
        return Bar(
            symbol=symbol,
            bar_start=self.bar_start,
            bar_end=self.bar_end,
            open=self.open,
            high=self.high,
            low=self.low,
            close=self.close,
            volume=self.volume,
            vwap=self.vwap,
            trades=self.trades,
            is_final=is_final,
        )


class BarBuilder:
    """One instance per (symbol, interval).

    Ticks are routed to their bucket's still-open bar regardless of arrival order, so a tick
    that's late (but still within `grace` of its bucket's close) is accounted for correctly.
    Bars are only finalized when `close_due(now)` is called — driven by the injected `Clock`,
    never a wall-clock timer — once `bar_end + grace <= now`.
    """

    def __init__(
        self, symbol: Symbol, interval: timedelta, grace: timedelta = timedelta(seconds=2)
    ) -> None:
        self._symbol = symbol
        self._interval = interval
        self._grace = grace
        self._open_bars: dict[datetime, _OpenBar] = {}

    def on_tick(self, at: datetime, price: float, qty: int) -> None:
        bucket_start = _bucket_start(at, self._interval)
        bar = self._open_bars.get(bucket_start)
        if bar is None:
            bar = _OpenBar(bucket_start, bucket_start + self._interval, price, price, price, price)
            self._open_bars[bucket_start] = bar
        bar.add_tick(price, qty)

    def close_due(self, now: datetime) -> list[Bar]:
        """Finalize and return every open bucket whose `bar_end + grace` has passed, in bucket
        order (oldest first)."""
        due = sorted(
            start for start, bar in self._open_bars.items() if bar.bar_end + self._grace <= now
        )
        return [self._open_bars.pop(start).to_bar(self._symbol, is_final=True) for start in due]

    def latest_open_bar(self) -> Bar | None:
        """A non-final snapshot of the most recently started bucket, if any — for live UI
        updates before that bucket closes (`live:{symbol}`, PHASE-02 §6.5.5)."""
        if not self._open_bars:
            return None
        latest_start = max(self._open_bars)
        return self._open_bars[latest_start].to_bar(self._symbol, is_final=False)
