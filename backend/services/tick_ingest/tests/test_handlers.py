import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

from stocksense_clock import ReplayClock
from stocksense_tick_ingest.gap_detector import GapDetector
from stocksense_tick_ingest.handlers import TickIngestHandler

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


def test_handle_batch_publishes_normalised_ticks_with_symbol() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        producer = AsyncMock()
        gap_detector = GapDetector(timedelta(seconds=30))
        handler = TickIngestHandler(
            clock, producer, gap_detector, archive=None, instrument_to_symbol={408065: "INFY"}
        )

        await handler.handle_batch([{"instrument_token": 408065, "last_price": 1500.5}])

        producer.publish.assert_awaited_once()
        args, kwargs = producer.publish.await_args
        assert args[0] == "market.ticks"
        assert args[1].instrument_token == 408065
        assert kwargs["symbol"] == "INFY"

    asyncio.run(run())


def test_handle_batch_records_tick_for_gap_detection() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        producer = AsyncMock()
        gap_detector = GapDetector(timedelta(seconds=30))
        handler = TickIngestHandler(
            clock, producer, gap_detector, archive=None, instrument_to_symbol={1: "INFY"}
        )

        await handler.handle_batch([{"instrument_token": 1, "last_price": 100.0}])

        assert gap_detector.check(1, START + timedelta(seconds=10)) is None
        assert gap_detector.check(1, START + timedelta(seconds=31)) is not None

    asyncio.run(run())


def test_handle_batch_archives_when_archive_provided() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        producer = AsyncMock()
        gap_detector = GapDetector(timedelta(seconds=30))
        archive = MagicMock()
        archive.add = MagicMock()  # TickArchive.add() is synchronous
        archive.flush = AsyncMock()
        archive.should_flush = False
        handler = TickIngestHandler(
            clock, producer, gap_detector, archive=archive, instrument_to_symbol={}
        )

        await handler.handle_batch([{"instrument_token": 1, "last_price": 100.0}])

        archive.add.assert_called_once_with({"instrument_token": 1, "last_price": 100.0})
        archive.flush.assert_not_called()

    asyncio.run(run())


def test_check_gaps_publishes_gap_detected_event() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        producer = AsyncMock()
        gap_detector = GapDetector(timedelta(seconds=30))
        gap_detector.record_tick(1, START)
        handler = TickIngestHandler(
            clock, producer, gap_detector, archive=None, instrument_to_symbol={1: "INFY"}
        )

        clock.advance_to(START + timedelta(seconds=31))
        await handler.check_gaps()

        producer.publish.assert_awaited_once()
        topic, payload = producer.publish.await_args.args
        assert topic == "market.gap.detected"
        assert payload.instrument_token == 1

    asyncio.run(run())


def test_check_gaps_publishes_nothing_when_no_gap() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        producer = AsyncMock()
        gap_detector = GapDetector(timedelta(seconds=30))
        gap_detector.record_tick(1, START)
        handler = TickIngestHandler(
            clock, producer, gap_detector, archive=None, instrument_to_symbol={1: "INFY"}
        )

        clock.advance_to(START + timedelta(seconds=5))
        await handler.check_gaps()

        producer.publish.assert_not_called()

    asyncio.run(run())


def test_check_gaps_is_silent_when_market_is_closed() -> None:
    async def run() -> None:
        saturday = datetime(2026, 9, 26, 13, 0, tzinfo=UTC)
        clock = ReplayClock(saturday, holidays=frozenset())
        producer = AsyncMock()
        gap_detector = GapDetector(timedelta(seconds=30))
        gap_detector.record_tick(1, saturday - timedelta(hours=1))
        handler = TickIngestHandler(
            clock, producer, gap_detector, archive=None, instrument_to_symbol={1: "INFY"}
        )

        await handler.check_gaps()

        producer.publish.assert_not_called()

    asyncio.run(run())
