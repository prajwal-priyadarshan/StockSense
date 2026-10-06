"""Conversions between quant forecasts and the forecast ledger rows (shared by the EOD job and
the belief engine, so neither has to import the other)."""

from __future__ import annotations

from datetime import datetime

from stocksense_data_access.forecasts_repo import NewForecast, StoredForecast
from stocksense_domain import Scenario
from stocksense_quant.forecaster import IssuedForecast
from stocksense_schemas import ForecastIssuedPayload


def to_new(issued: IssuedForecast, *, origin: str, known_time: datetime) -> NewForecast:
    return NewForecast(
        forecast_id=issued.forecast_id,
        symbol=issued.symbol,
        model=issued.model,
        horizon=issued.horizon,
        origin=origin,
        issued_known_time=known_time,
        issue_date=issued.issue_date,
        maturity_date=issued.maturity_date,
        issue_close=issued.issue_close,
        quantiles={str(t): v for t, v in issued.quantiles.items()},
        baseline_quantiles={str(t): v for t, v in issued.baseline_quantiles.items()},
        scenario_probs={k.value: v for k, v in issued.scenario_probs.items()},
        sigma_h=issued.sigma_h,
    )


def from_stored(row: StoredForecast) -> IssuedForecast:
    return IssuedForecast(
        forecast_id=row.forecast_id,
        symbol=row.symbol,
        model=row.model,
        horizon=row.horizon,
        issue_date=row.issue_date,
        maturity_date=row.maturity_date,
        issue_close=row.issue_close,
        quantiles={float(k): v for k, v in row.quantiles.items()},
        baseline_quantiles={float(k): v for k, v in row.baseline_quantiles.items()},
        scenario_probs={Scenario(k): v for k, v in row.scenario_probs.items()},
        sigma_h=row.sigma_h,
    )


def issued_payload(issued: IssuedForecast) -> ForecastIssuedPayload:
    return ForecastIssuedPayload(
        forecast_id=issued.forecast_id,
        symbol=issued.symbol,
        model=issued.model,
        horizon=issued.horizon,
        issue_date=issued.issue_date,
        maturity_date=issued.maturity_date,
        issue_close=issued.issue_close,
        quantiles={str(t): v for t, v in issued.quantiles.items()},
        baseline_quantiles={str(t): v for t, v in issued.baseline_quantiles.items()},
        scenario_probs={k.value: v for k, v in issued.scenario_probs.items()},
    )
