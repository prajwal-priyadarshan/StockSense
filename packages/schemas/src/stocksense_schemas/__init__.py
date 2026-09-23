"""StockSense schemas package: the event envelope and every event payload's Pydantic schema."""

from stocksense_schemas.config_events import ConfigChangedPayload
from stocksense_schemas.envelope import EventEnvelope, EventPayload, build_envelope
from stocksense_schemas.sample_events import SampleCreatedPayload, SampleProcessedPayload

__version__ = "0.1.0"

__all__ = [
    "ConfigChangedPayload",
    "EventEnvelope",
    "EventPayload",
    "SampleCreatedPayload",
    "SampleProcessedPayload",
    "build_envelope",
]
