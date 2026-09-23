import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

from stocksense_clock import ReplayClock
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
    handler = StreamEngineHandler(clock, producer, bar_writer, features_writer, live_state)
    return handler, producer, bar_writer, features_writer, live_state


def test_handle_tick_updates_live_state_without_closing_a_bar() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        handler, producer, bar_writer, features_writer, live_state = _make_handler(clock)

        await handler.handle_tick(_tick_envelope(100.0, 10, START))

        live_state.update_quote.assert_awaited_once_with("INFY", {"ltp": "100.0", "volume": "10"})
        bar_writer.write.assert_not_called()
        producer.publish.assert_not_called()

    asyncio.run(run())


def test_handle_tick_finalizes_and_publishes_bar_once_bucket_closes() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        handler, producer, bar_writer, features_writer, _live_state = _make_handler(clock)

        await handler.handle_tick(_tick_envelope(100.0, 10, START))
        clock.advance_to(START + timedelta(minutes=1, seconds=3))
        await handler.handle_tick(_tick_envelope(101.0, 5, START + timedelta(minutes=1, seconds=3)))

        bar_writer.write.assert_awaited_once()
        interval, bar = bar_writer.write.await_args.args
        assert interval == "1m"
        assert bar.close == 100.0

        producer.publish.assert_awaited_once()
        topic = producer.publish.await_args.args[0]
        assert topic == "market.bars.1m"

    asyncio.run(run())


def test_handle_tick_ignores_events_with_no_symbol() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        handler, producer, bar_writer, _features_writer, live_state = _make_handler(clock)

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
        handler, _producer, _bar_writer, features_writer, _live_state = _make_handler(clock)

        await handler.handle_tick(_tick_envelope(100.0, 10, START))
        clock.advance_to(START + timedelta(minutes=1, seconds=3))
        await handler.handle_tick(_tick_envelope(101.0, 5, clock.now()))
        clock.advance_to(START + timedelta(minutes=2, seconds=3))
        await handler.handle_tick(_tick_envelope(103.0, 5, clock.now()))

        assert features_writer.write_1m.await_count == 1  # first bar has no previous close yet
        columns = features_writer.write_1m.await_args.args[0]
        assert columns["log_return"] is not None

    asyncio.run(run())
