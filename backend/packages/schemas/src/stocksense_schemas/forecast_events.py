"""Forecast lifecycle payloads (TRD §6.2): `forecast.issued` when an EOD forecast is made and
`forecast.resolved` when its maturity close is known and it has been scored."""

from __future__ import annotations

from datetime import date
from typing import ClassVar

from stocksense_schemas.envelope import EventPayload
from stocksense_schemas.registry import register_payload


@register_payload
class ForecastIssuedPayload(EventPayload):
    EVENT_TYPE: ClassVar[str] = "forecast.issued"

    forecast_id: str
    symbol: str
    model: str
    horizon: int
    issue_date: date
    maturity_date: date
    issue_close: float
    quantiles: dict[str, float]  # keyed by quantile level, e.g. "0.1": log-return
    baseline_quantiles: dict[str, float]
    scenario_probs: dict[str, float]  # keyed by rerate / range / derate


@register_payload
class ForecastResolvedPayload(EventPayload):
    EVENT_TYPE: ClassVar[str] = "forecast.resolved"

    forecast_id: str
    symbol: str
    model: str
    horizon: int
    realised_return: float
    realised_scenario: str
    crps: float
    brier: float
    log_score: float
    covered_50: bool
    covered_80: bool
    covered_90: bool
    width_80: float
