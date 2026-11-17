from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from stocksense_schemas import (
    Bar1dPayload,
    Bar1mPayload,
    Bar1sPayload,
    GapDetectedPayload,
    SignalPayload,
    TickPayload,
    ViewSubscriptionsPayload,
    build_envelope,
)
from stocksense_schemas.envelope import EventEnvelope

NOW = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


def test_tick_payload_round_trips() -> None:
    tick = TickPayload(
        instrument_token=408065, ltp=1500.5, volume=1000, exchange_ts=NOW, recv_ts=NOW
    )
    envelope = build_envelope(tick, producer="tick-ingest@0.1.0", known_time=NOW, symbol="INFY")
    restored = EventEnvelope[TickPayload].model_validate_json(envelope.model_dump_json())
    assert restored.payload.instrument_token == 408065


def test_tick_payload_requires_aware_datetimes() -> None:
    with pytest.raises(ValidationError):
        TickPayload(
            instrument_token=1,
            ltp=1.0,
            volume=1,
            exchange_ts=datetime(2026, 9, 23),  # noqa: DTZ001
            recv_ts=NOW,
        )


@pytest.mark.parametrize(
    ("cls", "event_type"),
    [
        (Bar1sPayload, "market.bars.1s"),
        (Bar1mPayload, "market.bars.1m"),
        (Bar1dPayload, "market.bars.1d"),
    ],
)
def test_bar_payloads_have_distinct_event_types(cls: type, event_type: str) -> None:
    bar = cls(open=1, high=2, low=0.5, close=1.5, volume=100, bar_start=NOW, bar_end=NOW)
    assert event_type == bar.EVENT_TYPE


def test_signal_payload() -> None:
    signal = SignalPayload(
        signal_type="volume_z_score", value=3.5, threshold=3.0, window="5m", z_score=3.5
    )
    assert signal.EVENT_TYPE == "market.signals"


def test_gap_detected_payload() -> None:
    gap = GapDetectedPayload(
        instrument_token=408065, last_tick_at=NOW, detected_at=NOW, gap_seconds=30.0
    )
    assert gap.EVENT_TYPE == "market.gap.detected"


def test_view_subscriptions_payload() -> None:
    view = ViewSubscriptionsPayload(session_id="s1", symbols=["INFY", "TCS"])
    assert view.symbols == ["INFY", "TCS"]
