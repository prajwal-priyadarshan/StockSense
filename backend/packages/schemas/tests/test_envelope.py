import uuid
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from stocksense_schemas import ConfigChangedPayload, SampleCreatedPayload, build_envelope


def test_build_envelope_fills_event_type_and_schema_version() -> None:
    now = datetime.now(UTC)
    payload = SampleCreatedPayload(message="hello")
    envelope = build_envelope(payload, producer="sample-service@0.1.0", known_time=now)

    assert envelope.event_type == "sample.created"
    assert envelope.schema_version == SampleCreatedPayload.SCHEMA_VERSION
    assert envelope.known_time == now
    assert envelope.valid_time == now  # defaults to known_time when unset
    assert envelope.event_id.version == 7
    assert envelope.payload.message == "hello"


def test_envelope_round_trips_through_json() -> None:
    now = datetime.now(UTC)
    payload = ConfigChangedPayload(key="RISK_MAX_QTY", old=100, new=200, actor="operator")
    envelope = build_envelope(
        payload, producer="config-service@0.1.0", known_time=now, symbol=" infy "
    )

    dumped = envelope.model_dump_json()
    from stocksense_schemas.envelope import EventEnvelope

    restored = EventEnvelope[ConfigChangedPayload].model_validate_json(dumped)
    assert restored == envelope
    assert restored.symbol == "INFY"


def test_envelope_rejects_naive_datetime() -> None:
    payload = SampleCreatedPayload(message="hi")
    with pytest.raises(ValidationError):
        build_envelope(payload, producer="svc@0.1.0", known_time=datetime(2026, 1, 1))  # noqa: DTZ001


def test_envelope_rejects_non_uuid7_event_id() -> None:
    from stocksense_schemas.envelope import EventEnvelope

    payload = SampleCreatedPayload(message="hi")
    now = datetime.now(UTC)
    with pytest.raises(ValidationError):
        EventEnvelope[SampleCreatedPayload](
            event_id=uuid.uuid4(),
            event_type=payload.EVENT_TYPE,
            schema_version=payload.SCHEMA_VERSION,
            valid_time=now,
            known_time=now,
            producer="svc@0.1.0",
            correlation_id=uuid.uuid4(),
            payload=payload,
        )


def test_payloads_are_frozen_and_reject_extra_fields() -> None:
    payload = SampleCreatedPayload(message="hi")
    with pytest.raises(ValidationError):
        payload.message = "changed"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        SampleCreatedPayload(message="hi", extra_field="nope")  # type: ignore[call-arg]
