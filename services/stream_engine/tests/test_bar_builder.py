from datetime import UTC, datetime, timedelta

from stocksense_domain import Symbol
from stocksense_stream_engine.bar_builder import BarBuilder

SYMBOL = Symbol("INFY")
T0 = datetime(2026, 9, 23, 4, 0, 0, tzinfo=UTC)  # aligned to a minute boundary


def test_single_tick_produces_no_bar_until_next_bucket() -> None:
    builder = BarBuilder(SYMBOL, timedelta(minutes=1))
    builder.on_tick(T0, price=100.0, qty=10)
    assert builder.close_due(T0) == []


def test_ticks_within_same_bucket_aggregate_into_one_bar() -> None:
    builder = BarBuilder(SYMBOL, timedelta(minutes=1))
    builder.on_tick(T0, price=100.0, qty=10)
    builder.on_tick(T0 + timedelta(seconds=10), price=102.0, qty=5)
    builder.on_tick(T0 + timedelta(seconds=20), price=99.0, qty=20)
    builder.on_tick(T0 + timedelta(seconds=30), price=101.0, qty=15)

    # Advance well past this bucket's close + grace to force finalization.
    bars = builder.close_due(T0 + timedelta(minutes=1, seconds=5))

    assert len(bars) == 1
    bar = bars[0]
    assert bar.open == 100.0
    assert bar.high == 102.0
    assert bar.low == 99.0
    assert bar.close == 101.0
    assert bar.volume == 50
    assert bar.trades == 4
    assert bar.is_final is True
    assert bar.bar_start == T0
    assert bar.bar_end == T0 + timedelta(minutes=1)


def test_vwap_is_volume_weighted() -> None:
    builder = BarBuilder(SYMBOL, timedelta(minutes=1))
    builder.on_tick(T0, price=100.0, qty=10)  # 1000
    builder.on_tick(T0, price=200.0, qty=10)  # 2000
    bars = builder.close_due(T0 + timedelta(minutes=1, seconds=5))
    assert bars[0].vwap == 150.0  # (1000+2000)/20


def test_late_tick_within_grace_updates_the_correct_still_open_bucket() -> None:
    builder = BarBuilder(SYMBOL, timedelta(minutes=1), grace=timedelta(seconds=5))
    builder.on_tick(T0, price=100.0, qty=10)
    # A tick whose own event time already belongs to the next bucket arrives...
    builder.on_tick(T0 + timedelta(minutes=1, seconds=1), price=105.0, qty=5)
    # ...then a genuinely late tick arrives - its event time is still within the *first*
    # bucket's range (delayed by the network, say), so it must update bucket 1, not bucket 2.
    builder.on_tick(T0 + timedelta(seconds=55), price=103.0, qty=1)

    # Not yet due: first bucket's grace (bar_end + 5s = T0+65s) hasn't passed.
    assert builder.close_due(T0 + timedelta(minutes=1, seconds=3)) == []

    bars = builder.close_due(T0 + timedelta(minutes=1, seconds=6))
    assert len(bars) == 1
    assert bars[0].close == 103.0  # the late tick updated the first bucket, not the second
    assert bars[0].volume == 11


def test_close_due_returns_multiple_bars_in_order() -> None:
    builder = BarBuilder(SYMBOL, timedelta(minutes=1))  # default grace: 2s
    builder.on_tick(T0, price=100.0, qty=1)
    builder.on_tick(T0 + timedelta(minutes=1), price=101.0, qty=1)
    builder.on_tick(T0 + timedelta(minutes=2), price=102.0, qty=1)

    # Only the first two buckets' (bar_end + grace) have passed at this instant.
    bars = builder.close_due(T0 + timedelta(minutes=2, seconds=3))

    assert [b.bar_start for b in bars] == [T0, T0 + timedelta(minutes=1)]
    # The third (most recent) bucket is still open, not yet due.
    latest = builder.latest_open_bar()
    assert latest is not None
    assert latest.bar_start == T0 + timedelta(minutes=2)


def test_latest_open_bar_is_none_when_nothing_open() -> None:
    builder = BarBuilder(SYMBOL, timedelta(minutes=1))
    assert builder.latest_open_bar() is None


def test_latest_open_bar_is_not_final() -> None:
    builder = BarBuilder(SYMBOL, timedelta(minutes=1))
    builder.on_tick(T0, price=100.0, qty=1)
    snapshot = builder.latest_open_bar()
    assert snapshot is not None
    assert snapshot.is_final is False
