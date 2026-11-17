import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from unittest.mock import AsyncMock

from stocksense_data_access import BitemporalRepository
from stocksense_sample.handlers import SampleHandler
from stocksense_schemas import SampleCreatedPayload, build_envelope

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


class _FakeConnection:
    def __init__(self) -> None:
        self.executed: list[tuple[str, tuple[object, ...]]] = []

    async def execute(self, query: str, *params: object) -> None:
        self.executed.append((query, params))


class _FakePool:
    def __init__(self, connection: _FakeConnection) -> None:
        self._connection = connection

    @asynccontextmanager
    async def connection(self):  # noqa: ANN201
        yield self._connection


def test_handle_sample_created_inserts_ledger_row_and_publishes_processed() -> None:
    async def run() -> None:
        conn = _FakeConnection()
        repo = BitemporalRepository(_FakePool(conn), table="ledger.events")  # type: ignore[arg-type]
        producer = AsyncMock()
        handler = SampleHandler(repo, producer)

        envelope = build_envelope(
            SampleCreatedPayload(message="hello"),
            producer="test@0.1.0",
            known_time=START,
            symbol="INFY",
        )

        await handler.handle_sample_created(envelope)

        assert len(conn.executed) == 1
        query, params = conn.executed[0]
        assert "INSERT INTO ledger.events" in query
        assert "ON CONFLICT (event_id, known_time) DO NOTHING" in query
        assert envelope.event_id in params
        assert json.dumps(envelope.trace) in params

        producer.publish.assert_awaited_once()
        args, kwargs = producer.publish.await_args
        assert args[0] == "sample.processed"
        assert args[1].source_event_id == envelope.event_id
        assert args[1].message == "hello"
        assert kwargs["symbol"] == "INFY"
        assert kwargs["correlation_id"] == envelope.correlation_id
        assert kwargs["causation_id"] == envelope.event_id

    asyncio.run(run())


def test_handle_sample_created_increments_events_processed_metric() -> None:
    from stocksense_sample.handlers import events_processed_total

    async def run() -> None:
        conn = _FakeConnection()
        repo = BitemporalRepository(_FakePool(conn), table="ledger.events")  # type: ignore[arg-type]
        producer = AsyncMock()
        handler = SampleHandler(repo, producer)

        metric = events_processed_total.labels(topic="sample.created")
        before = metric._value.get()  # noqa: SLF001 - prometheus_client's own test pattern

        envelope = build_envelope(
            SampleCreatedPayload(message="hi"), producer="test@0.1.0", known_time=START
        )
        await handler.handle_sample_created(envelope)

        assert metric._value.get() == before + 1  # noqa: SLF001

    asyncio.run(run())
