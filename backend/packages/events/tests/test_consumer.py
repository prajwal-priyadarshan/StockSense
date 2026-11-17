import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from stocksense_clock import ReplayClock
from stocksense_events import DlqPublisher, EventConsumer, IdempotencyGuard
from stocksense_schemas import SampleCreatedPayload, build_envelope

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


class _FakeRecord:
    def __init__(self, value: bytes) -> None:
        self.value = value


class _FakeAIOKafkaConsumer:
    def __init__(self, records: list[_FakeRecord]) -> None:
        self._records = records
        self.start = AsyncMock()
        self.stop = AsyncMock()
        self.commit = AsyncMock()

    def __aiter__(self) -> "_FakeAIOKafkaConsumer":
        self._iterator = iter(self._records)
        return self

    async def __anext__(self) -> _FakeRecord:
        try:
            return next(self._iterator)
        except StopIteration:
            raise StopAsyncIteration from None


def _sample_envelope_bytes(message: str = "hi") -> bytes:
    envelope = build_envelope(
        SampleCreatedPayload(message=message), producer="test@0.1.0", known_time=START
    )
    return envelope.model_dump_json().encode("utf-8")


def _make_consumer(
    records: list[_FakeRecord], *, idempotency_result: bool = True, max_retries: int = 3
) -> tuple[EventConsumer[SampleCreatedPayload], _FakeAIOKafkaConsumer, AsyncMock, AsyncMock]:
    fake_kafka_consumer = _FakeAIOKafkaConsumer(records)
    idempotency = AsyncMock(spec=IdempotencyGuard)
    idempotency.is_new.return_value = idempotency_result
    dlq_producer = AsyncMock()
    dlq = DlqPublisher(dlq_producer)
    clock = ReplayClock(START, holidays=frozenset())

    consumer: EventConsumer[SampleCreatedPayload] = EventConsumer(
        brokers="localhost:9092",
        topic="sample.created",
        group_id="sample-consumer",
        payload_type=SampleCreatedPayload,
        idempotency=idempotency,
        dlq=dlq,
        clock=clock,
        max_retries=max_retries,
        base_backoff_seconds=0.001,
    )
    return consumer, fake_kafka_consumer, idempotency, dlq_producer


def test_successful_handling_commits_once_and_calls_handler() -> None:
    async def run() -> None:
        records = [_FakeRecord(_sample_envelope_bytes())]
        consumer, fake_kafka_consumer, _idem, dlq_producer = _make_consumer(records)
        handled = []

        async def handler(envelope) -> None:  # noqa: ANN001
            handled.append(envelope.payload.message)

        with patch("stocksense_events.consumer.AIOKafkaConsumer", return_value=fake_kafka_consumer):
            await consumer.start()
            await consumer.run(handler)

        assert handled == ["hi"]
        assert fake_kafka_consumer.commit.await_count == 1
        dlq_producer.send_and_wait.assert_not_called()

    asyncio.run(run())


def test_invalid_envelope_goes_to_dlq_and_skips_handler() -> None:
    async def run() -> None:
        records = [_FakeRecord(b"not valid json envelope")]
        consumer, fake_kafka_consumer, _idem, dlq_producer = _make_consumer(records)
        handled = []

        async def handler(envelope) -> None:  # noqa: ANN001
            handled.append(envelope)

        with patch("stocksense_events.consumer.AIOKafkaConsumer", return_value=fake_kafka_consumer):
            await consumer.start()
            await consumer.run(handler)

        assert handled == []
        dlq_producer.send_and_wait.assert_awaited_once()
        assert fake_kafka_consumer.commit.await_count == 1

    asyncio.run(run())


def test_duplicate_event_skips_handler_but_commits() -> None:
    async def run() -> None:
        records = [_FakeRecord(_sample_envelope_bytes())]
        consumer, fake_kafka_consumer, idempotency, dlq_producer = _make_consumer(
            records, idempotency_result=False
        )
        handled = []

        async def handler(envelope) -> None:  # noqa: ANN001
            handled.append(envelope)

        with patch("stocksense_events.consumer.AIOKafkaConsumer", return_value=fake_kafka_consumer):
            await consumer.start()
            await consumer.run(handler)

        assert handled == []
        idempotency.is_new.assert_awaited_once()
        assert fake_kafka_consumer.commit.await_count == 1
        dlq_producer.send_and_wait.assert_not_called()

    asyncio.run(run())


def test_handler_failure_retries_then_succeeds() -> None:
    async def run() -> None:
        records = [_FakeRecord(_sample_envelope_bytes())]
        consumer, fake_kafka_consumer, _idem, dlq_producer = _make_consumer(records, max_retries=3)
        attempts = []

        async def handler(envelope) -> None:  # noqa: ANN001
            attempts.append(1)
            if len(attempts) < 3:
                raise RuntimeError("transient failure")

        with patch("stocksense_events.consumer.AIOKafkaConsumer", return_value=fake_kafka_consumer):
            await consumer.start()
            await consumer.run(handler)

        assert len(attempts) == 3
        dlq_producer.send_and_wait.assert_not_called()
        assert fake_kafka_consumer.commit.await_count == 1

    asyncio.run(run())


def test_handler_failure_exceeding_max_retries_goes_to_dlq() -> None:
    async def run() -> None:
        records = [_FakeRecord(_sample_envelope_bytes())]
        consumer, fake_kafka_consumer, _idem, dlq_producer = _make_consumer(records, max_retries=2)
        attempts = []

        async def handler(envelope) -> None:  # noqa: ANN001
            attempts.append(1)
            raise RuntimeError("permanent failure")

        with patch("stocksense_events.consumer.AIOKafkaConsumer", return_value=fake_kafka_consumer):
            await consumer.start()
            await consumer.run(handler)

        assert len(attempts) == 3  # 1 initial + 2 retries
        dlq_producer.send_and_wait.assert_awaited_once()
        assert fake_kafka_consumer.commit.await_count == 1

    asyncio.run(run())


def test_a_tenant_scoped_event_without_a_tenant_is_refused_not_handled() -> None:
    from stocksense_schemas import AlertTriggeredPayload

    def alert(tenant_id: str) -> bytes:
        payload = AlertTriggeredPayload(
            alert_id="a", rule_id="r", subject="INFY", severity="info", value=0.5,
            fired_at=START, causes=[], tenant_id=tenant_id,
        )  # fmt: skip
        return build_envelope(payload, producer="t", known_time=START).model_dump_json().encode()

    async def run(raw: bytes) -> tuple[list[object], int]:
        fake = _FakeAIOKafkaConsumer([_FakeRecord(raw)])
        idempotency = AsyncMock(spec=IdempotencyGuard)
        idempotency.is_new.return_value = True
        dlq_producer = AsyncMock()
        consumer: EventConsumer[AlertTriggeredPayload] = EventConsumer(
            brokers="x", topic="alert.triggered", group_id="g", payload_type=AlertTriggeredPayload,
            idempotency=idempotency, dlq=DlqPublisher(dlq_producer),
            clock=ReplayClock(START, holidays=frozenset()), base_backoff_seconds=0.001,
        )  # fmt: skip
        handled: list[object] = []

        async def handler(envelope) -> None:  # noqa: ANN001
            handled.append(envelope)

        with patch("stocksense_events.consumer.AIOKafkaConsumer", return_value=fake):
            await consumer.start()
            await consumer.run(handler)
        return handled, dlq_producer.send_and_wait.await_count

    handled, dead = asyncio.run(run(alert("")))
    assert handled == [] and dead == 1  # no tenant: refused
    handled, dead = asyncio.run(run(alert("11111111-1111-1111-1111-111111111111")))
    assert len(handled) == 1 and dead == 0
