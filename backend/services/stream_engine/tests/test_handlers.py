import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from stocksense_clock import ReplayClock
from stocksense_domain import Bar, Symbol
from stocksense_schemas import TickPayload, build_envelope
from stocksense_stream_engine.handlers import StreamEngineHandler

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


def _tick_envelope(price: float, volume: int, known_time: datetime, symbol: str = "INFY"):
    payload = TickPayload(
        instrument_token=408065,
        ltp=price,
        volume=volume,
        exchange_ts=known_time,
        recv_ts=known_time,
    )
    return build_envelope(
        payload, producer="tick-ingest@0.1.0", known_time=known_time, symbol=symbol
    )


def _make_handler(clock: ReplayClock):
    producer = AsyncMock()
    bar_writer = AsyncMock()
    features_writer = AsyncMock()
    live_state = AsyncMock()
    bars_repo = AsyncMock()
    bars_repo.read_bars.return_value = []  # no history by default: gap/volume-z stay None
    handler = StreamEngineHandler(
        clock, producer, bar_writer, features_writer, live_state, bars_repo
    )
    return handler, producer, bar_writer, features_writer, live_state, bars_repo


def test_handle_tick_updates_live_state_without_closing_a_bar() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        handler, producer, bar_writer, _features_writer, live_state, _bars_repo = _make_handler(
            clock
        )

        await handler.handle_tick(_tick_envelope(100.0, 10, START))

        live_state.update_quote.assert_awaited_once_with(
            "INFY", {"ltp": "100.0", "volume": "10", "recv_ts": START.isoformat()}
        )
        bar_writer.write.assert_not_called()
        producer.publish.assert_not_called()

    asyncio.run(run())


def test_handle_tick_finalizes_and_publishes_bar_once_bucket_closes() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        handler, producer, bar_writer, _features_writer, _live_state, _bars_repo = _make_handler(
            clock
        )

        await handler.handle_tick(_tick_envelope(100.0, 10, START))
        clock.advance_to(START + timedelta(minutes=1, seconds=3))
        await handler.handle_tick(_tick_envelope(101.0, 5, START + timedelta(minutes=1, seconds=3)))

        # Both the 1s bucket from the first tick and the 1m bucket are now due, so each builder
        # writes and publishes its own closed bar (1s first, then 1m, per handle_tick's order).
        bars_by_interval = dict(c.args for c in bar_writer.write.await_args_list)
        assert set(bars_by_interval) == {"1s", "1m"}
        assert bars_by_interval["1m"].close == 100.0

        topics = [c.args[0] for c in producer.publish.await_args_list]
        assert topics == ["market.bars.1s", "market.bars.1m"]

    asyncio.run(run())


def test_volume_z_score_signal_fires_and_publishes_to_market_signals() -> None:
    async def run() -> None:
        # 09:15 IST (session open) is 03:45 UTC, so the first bar is minute-of-session 0.
        session_open = datetime(2026, 9, 23, 3, 45, tzinfo=UTC)
        clock = ReplayClock(session_open, holidays=frozenset())

        # A tight historical profile for minute 0 (volumes 10 and 20) so a bar with real volume
        # produces a z-score far past the threshold.
        def _history_bar(day: int, volume: int) -> Bar:
            start = datetime(2026, 9, day, 3, 45, tzinfo=UTC)
            return Bar(
                symbol=Symbol("INFY"),
                bar_start=start,
                bar_end=start + timedelta(minutes=1),
                open=100.0,
                high=100.0,
                low=100.0,
                close=100.0,
                volume=volume,
            )

        producer = AsyncMock()
        bar_writer = AsyncMock()
        features_writer = AsyncMock()
        live_state = AsyncMock()
        bars_repo = AsyncMock()

        async def read_bars(interval, symbol, start, end):
            return [_history_bar(21, 10), _history_bar(22, 20)] if interval == "1m" else []

        bars_repo.read_bars.side_effect = read_bars
        handler = StreamEngineHandler(
            clock, producer, bar_writer, features_writer, live_state, bars_repo
        )

        # First tick sets the cumulative-volume baseline; the second, still in the same minute,
        # carries the real traded volume; the third rolls into the next minute and closes the bar.
        await handler.handle_tick(_tick_envelope(100.0, 1000, session_open))
        clock.advance_to(session_open + timedelta(seconds=30))
        await handler.handle_tick(
            _tick_envelope(100.0, 500_000, session_open + timedelta(seconds=30))
        )
        clock.advance_to(session_open + timedelta(minutes=1, seconds=3))
        await handler.handle_tick(
            _tick_envelope(100.0, 500_000, session_open + timedelta(minutes=1, seconds=3))
        )

        signal_calls = [
            c for c in producer.publish.await_args_list if c.args[0] == "market.signals"
        ]
        assert len(signal_calls) == 1
        payload = signal_calls[0].args[1]
        assert payload.signal_type == "volume_z_score"
        assert payload.window == "1m"

    asyncio.run(run())


def test_handle_tick_ignores_events_with_no_symbol() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        handler, producer, bar_writer, _features_writer, live_state, _bars_repo = _make_handler(
            clock
        )

        tick_payload = _tick_envelope(100.0, 10, START).payload
        no_symbol_envelope = build_envelope(
            tick_payload, producer="x@0.1.0", known_time=START, symbol=None
        )

        await handler.handle_tick(no_symbol_envelope)

        live_state.update_quote.assert_not_called()
        bar_writer.write.assert_not_called()
        producer.publish.assert_not_called()

    asyncio.run(run())


def test_second_bar_computes_log_return_and_writes_features() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        handler, _producer, _bar_writer, features_writer, _live_state, _bars_repo = _make_handler(
            clock
        )

        await handler.handle_tick(_tick_envelope(100.0, 10, START))
        clock.advance_to(START + timedelta(minutes=1, seconds=3))
        await handler.handle_tick(_tick_envelope(101.0, 5, clock.now()))
        clock.advance_to(START + timedelta(minutes=2, seconds=3))
        await handler.handle_tick(_tick_envelope(103.0, 5, clock.now()))

        # Two bars finalize; every finalized bar gets a features row (not just the second one),
        # but the first bar's `log_return` is None since there's no previous close to compare.
        assert features_writer.write_1m.await_count == 2
        first_columns, second_columns = (
            c.args[0] for c in features_writer.write_1m.await_args_list
        )
        assert first_columns["log_return"] is None
        assert second_columns["log_return"] is not None

    asyncio.run(run())


def test_realized_vol_5m_and_30m_are_both_wired() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        handler, _producer, _bar_writer, features_writer, _live_state, _bars_repo = _make_handler(
            clock
        )

        price = 100.0
        for minute in range(7):
            await handler.handle_tick(_tick_envelope(price, 5, clock.now()))
            clock.advance_to(START + timedelta(minutes=minute + 1, seconds=3))
            price += 1.0

        columns_by_call = [c.args[0] for c in features_writer.write_1m.await_args_list]
        # realized_vol_5m fills after 5 returns (bar #6), 30m never fills in this short run.
        assert columns_by_call[-1]["realized_vol_5m"] is not None
        assert all(c["realized_vol_30m"] is None for c in columns_by_call)

    asyncio.run(run())


def test_vwap_deviation_uses_the_closed_bars_vwap() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        handler, _producer, _bar_writer, features_writer, _live_state, _bars_repo = _make_handler(
            clock
        )

        await handler.handle_tick(_tick_envelope(100.0, 10, START))
        clock.advance_to(START + timedelta(minutes=1, seconds=3))
        await handler.handle_tick(_tick_envelope(101.0, 5, clock.now()))
        clock.advance_to(START + timedelta(minutes=2, seconds=3))
        await handler.handle_tick(_tick_envelope(103.0, 5, clock.now()))

        columns = features_writer.write_1m.await_args.args[0]
        assert columns["vwap_deviation"] is not None

    asyncio.run(run())


def test_gap_and_volume_z_stay_none_without_backfilled_history() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        handler, _producer, _bar_writer, features_writer, _live_state, bars_repo = _make_handler(
            clock
        )
        bars_repo.read_bars.return_value = []  # no backfilled history for this symbol

        await handler.handle_tick(_tick_envelope(100.0, 10, START))
        clock.advance_to(START + timedelta(minutes=1, seconds=3))
        await handler.handle_tick(_tick_envelope(101.0, 5, clock.now()))
        clock.advance_to(START + timedelta(minutes=2, seconds=3))
        await handler.handle_tick(_tick_envelope(103.0, 5, clock.now()))

        columns = features_writer.write_1m.await_args.args[0]
        assert columns["gap_vs_prev_close"] is None
        assert columns["volume_z_score"] is None

    asyncio.run(run())


def test_gap_vs_prev_close_uses_prior_days_close_on_first_bar_of_session() -> None:
    async def run() -> None:
        # 09:15 IST (the normal session's open) is 03:45 UTC; `START` above is 04:00 UTC
        # (09:30 IST), 15 minutes into the session, so it can't exercise the opening-minute path.
        session_open = datetime(2026, 9, 23, 3, 45, tzinfo=UTC)
        clock = ReplayClock(session_open, holidays=frozenset())

        prev_close_bar = Bar(
            symbol=Symbol("INFY"),
            bar_start=datetime(2026, 9, 22, tzinfo=UTC),
            bar_end=datetime(2026, 9, 23, tzinfo=UTC),
            open=98.0,
            high=102.0,
            low=97.0,
            close=99.0,
            volume=1000,
        )

        producer = AsyncMock()
        bar_writer = AsyncMock()
        features_writer = AsyncMock()
        live_state = AsyncMock()
        bars_repo = AsyncMock()

        async def read_bars(interval, symbol, start, end):
            return [prev_close_bar] if interval == "1d" else []

        bars_repo.read_bars.side_effect = read_bars
        handler = StreamEngineHandler(
            clock, producer, bar_writer, features_writer, live_state, bars_repo
        )

        await handler.handle_tick(_tick_envelope(100.0, 10, session_open))
        clock.advance_to(session_open + timedelta(minutes=1, seconds=3))
        second_tick_time = clock.now()
        await handler.handle_tick(_tick_envelope(101.0, 5, second_tick_time))

        columns = features_writer.write_1m.await_args.args[0]
        assert columns["gap_vs_prev_close"] == pytest.approx((100.0 - 99.0) / 99.0)

        live_state.update_quote.assert_awaited_with(
            "INFY",
            {
                "ltp": "101.0",
                "volume": "5",
                "recv_ts": second_tick_time.isoformat(),
                "prev_close": "99.0",
            },
        )

    asyncio.run(run())


def test_bar_volume_is_the_shares_traded_between_ticks_not_the_cumulative_total() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        handler, _producer, bar_writer, _features_writer, _live_state, _bars_repo = _make_handler(
            clock
        )
        # Broker volume is cumulative for the session: 1000 -> 1500 -> 1800 is 800 traded.
        for offset, cumulative in [(0, 1000), (10, 1500), (20, 1800)]:
            at = START + timedelta(seconds=offset)
            clock.advance_to(at)
            await handler.handle_tick(_tick_envelope(100.0, cumulative, at))
        clock.advance_to(START + timedelta(minutes=1, seconds=3))
        await handler.handle_tick(
            _tick_envelope(101.0, 1800, START + timedelta(minutes=1, seconds=3))
        )

        _interval, bar = bar_writer.write.await_args.args
        assert bar.volume == 800

    asyncio.run(run())


def test_bar_volume_after_a_new_session_counts_the_volume_traded_so_far() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        handler, _producer, bar_writer, _features_writer, _live_state, _bars_repo = _make_handler(
            clock
        )
        # The cumulative count falls back to zero at the start of a new session, so the 200
        # shares traded since then are the volume for that tick.
        for offset, cumulative in [(0, 5000), (10, 5100), (20, 200)]:
            at = START + timedelta(seconds=offset)
            clock.advance_to(at)
            await handler.handle_tick(_tick_envelope(100.0, cumulative, at))
        clock.advance_to(START + timedelta(minutes=1, seconds=3))
        await handler.handle_tick(
            _tick_envelope(101.0, 200, START + timedelta(minutes=1, seconds=3))
        )

        _interval, bar = bar_writer.write.await_args.args
        assert bar.volume == 100 + 200

    asyncio.run(run())
