import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from stocksense_clock import ReplayClock
from stocksense_events import EventProducer
from stocksense_schemas import SampleCreatedPayload

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


def test_publish_builds_envelope_and_confirms_delivery_by_default() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        fake_producer = AsyncMock()
        with patch("stocksense_events.producer.AIOKafkaProducer", return_value=fake_producer):
            producer = EventProducer("localhost:9092", "sample-service@0.1.0", clock)
            await producer.start()
            fake_producer.start.assert_awaited_once()

            envelope = await producer.publish(
                "sample.created", SampleCreatedPayload(message="hi"), symbol="infy"
            )

            assert envelope.event_type == "sample.created"
            assert envelope.producer == "sample-service@0.1.0"
            assert envelope.known_time == START
            assert envelope.symbol == "INFY"

            fake_producer.send_and_wait.assert_awaited_once()
            args, kwargs = fake_producer.send_and_wait.await_args
            assert args[0] == "sample.created"
            assert kwargs["key"] == b"INFY"
            fake_producer.send.assert_not_called()

            await producer.stop()
            fake_producer.stop.assert_awaited_once()

    asyncio.run(run())


def test_publish_without_confirm_delivery_uses_fire_and_forget_send() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        fake_producer = AsyncMock()
        with patch("stocksense_events.producer.AIOKafkaProducer", return_value=fake_producer):
            producer = EventProducer("localhost:9092", "sample-service@0.1.0", clock)
            await producer.start()

            await producer.publish(
                "sample.created", SampleCreatedPayload(message="hi"), confirm_delivery=False
            )

            fake_producer.send.assert_awaited_once()
            fake_producer.send_and_wait.assert_not_called()

    asyncio.run(run())


def test_publish_before_start_raises() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        producer = EventProducer("localhost:9092", "svc@0.1.0", clock)
        with pytest.raises(RuntimeError, match="not started"):
            await producer.publish("sample.created", SampleCreatedPayload(message="hi"))

    asyncio.run(run())


def test_publish_raw_sends_bytes_verbatim_with_no_envelope_built() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        fake_producer = AsyncMock()
        with patch("stocksense_events.producer.AIOKafkaProducer", return_value=fake_producer):
            producer = EventProducer("localhost:9092", "svc@0.1.0", clock)
            await producer.start()

            await producer.publish_raw("replay.run1.sample.created", b"exact-bytes", key=b"INFY")

            fake_producer.send_and_wait.assert_awaited_once_with(
                "replay.run1.sample.created", value=b"exact-bytes", key=b"INFY"
            )

    asyncio.run(run())


def test_publish_raw_before_start_raises() -> None:
    async def run() -> None:
        clock = ReplayClock(START, holidays=frozenset())
        producer = EventProducer("localhost:9092", "svc@0.1.0", clock)
        with pytest.raises(RuntimeError, match="not started"):
            await producer.publish_raw("some.topic", b"data")

    asyncio.run(run())
