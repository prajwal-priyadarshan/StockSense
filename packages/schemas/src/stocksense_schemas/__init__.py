"""StockSense schemas package: the event envelope and every event payload's Pydantic schema."""

from stocksense_schemas.api_models import (
    BarModel,
    CalibrationResponse,
    CalibrationWindowModel,
    DashboardResponse,
    ForecastModel,
    QuoteModel,
    StockPageResponse,
    SystemStatusResponse,
    WatchlistResponse,
    WatchlistUpdateRequest,
)
from stocksense_schemas.config_events import ConfigChangedPayload
from stocksense_schemas.drift_events import DriftDetectedPayload
from stocksense_schemas.envelope import EventEnvelope, EventPayload, build_envelope
from stocksense_schemas.forecast_events import ForecastIssuedPayload, ForecastResolvedPayload
from stocksense_schemas.market_events import (
    Bar1dPayload,
    Bar1mPayload,
    Bar1sPayload,
    GapDetectedPayload,
    SignalPayload,
    TickPayload,
)
from stocksense_schemas.sample_events import SampleCreatedPayload, SampleProcessedPayload
from stocksense_schemas.view_events import ViewSubscriptionsPayload

__version__ = "0.1.0"

__all__ = [
    "Bar1dPayload",
    "Bar1mPayload",
    "Bar1sPayload",
    "BarModel",
    "CalibrationResponse",
    "CalibrationWindowModel",
    "ForecastModel",
    "ConfigChangedPayload",
    "DashboardResponse",
    "DriftDetectedPayload",
    "ForecastIssuedPayload",
    "ForecastResolvedPayload",
    "EventEnvelope",
    "EventPayload",
    "GapDetectedPayload",
    "QuoteModel",
    "SampleCreatedPayload",
    "SampleProcessedPayload",
    "SignalPayload",
    "StockPageResponse",
    "SystemStatusResponse",
    "TickPayload",
    "ViewSubscriptionsPayload",
    "WatchlistResponse",
    "WatchlistUpdateRequest",
    "build_envelope",
]
