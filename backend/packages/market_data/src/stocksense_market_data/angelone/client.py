"""Angel One instrument master + historical candles behind `MarketDataClient`.

Blocking (the SDK uses `requests`); callers wrap it in `asyncio.to_thread`, exactly as they do for
`KiteConnect`. Historical limits (docs/research/angel-one.md): 1-minute candles are capped at 30
days per request and the endpoint allows ~3 requests/second, so each call is followed by a short
sleep and rate-limit rejections and network timeouts are retried with backoff.
"""

from __future__ import annotations

import json
import time
import urllib.request
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

import requests
from SmartApi.smartExceptions import DataException

from stocksense_market_data.angelone.mapping import (
    candle_to_dict,
    format_angel_datetime,
    scrip_to_instrument_row,
    to_angel_interval,
)

SCRIP_MASTER_URL = (
    "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
)
MINUTE_WINDOW_DAYS = 30


class AngelOneError(RuntimeError):
    def __init__(self, message: str, error_code: str | None = None) -> None:
        super().__init__(f"{message} (code {error_code})" if error_code else message)
        self.error_code = error_code


def fetch_scrip_master(url: str = SCRIP_MASTER_URL, timeout: float = 120.0) -> list[dict[str, Any]]:
    with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 - fixed https URL
        data: list[dict[str, Any]] = json.load(response)
    return data


class AngelOneClient:
    def __init__(
        self,
        smart: Any,
        *,
        scrip_master_fetcher: Callable[[], list[dict[str, Any]]] = fetch_scrip_master,
        sleep: Callable[[float], None] = time.sleep,
        request_interval_seconds: float = 0.4,
        max_attempts: int = 3,
        retry_backoff_seconds: float = 1.0,
    ) -> None:
        self._smart = smart
        self._fetch_scrip_master = scrip_master_fetcher
        self._sleep = sleep
        self._request_interval = request_interval_seconds
        self._max_attempts = max_attempts
        self._retry_backoff = retry_backoff_seconds

    def instruments(self, exchange: str) -> list[dict[str, Any]]:
        if exchange != "NSE":
            raise ValueError(f"Angel One adapter supports NSE cash equities only, got {exchange!r}")
        rows = (scrip_to_instrument_row(raw) for raw in self._fetch_scrip_master())
        return [row for row in rows if row is not None]

    def historical_data(
        self,
        instrument_token: int,
        from_date: date | datetime,
        to_date: date | datetime,
        interval: str,
    ) -> list[dict[str, Any]]:
        params = {
            "exchange": "NSE",
            "symboltoken": str(instrument_token),
            "interval": to_angel_interval(interval),
            "fromdate": format_angel_datetime(from_date, end_of_day=False),
            "todate": format_angel_datetime(to_date, end_of_day=True),
        }
        response = self._get_candles(params)
        return [candle_to_dict(candle) for candle in response.get("data") or []]

    def _get_candles(self, params: dict[str, str]) -> dict[str, Any]:
        for attempt in range(1, self._max_attempts + 1):
            try:
                response: dict[str, Any] = self._smart.getCandleData(dict(params))
            except requests.exceptions.RequestException as exc:
                # The SDK has a fixed 7 s timeout and Angel's API is sometimes slower than that.
                if attempt < self._max_attempts:
                    self._sleep(self._retry_backoff * 2 ** (attempt - 1))
                    continue
                raise AngelOneError(f"network error: {type(exc).__name__}") from exc
            except DataException as exc:
                # The SDK raises this (instead of returning {"status": False, ...}) when the
                # backend's raw response isn't JSON at all, which is how rate-limit rejections
                # ("Access denied because of exceeding access rate") surface for this endpoint.
                if "access rate" in str(exc).lower() and attempt < self._max_attempts:
                    self._sleep(self._retry_backoff * 2 ** (attempt - 1))
                    continue
                raise AngelOneError(str(exc)) from exc
            self._sleep(self._request_interval)
            if response.get("status"):
                return response
            message = str(response.get("message") or "unknown error")
            code = response.get("errorcode") or response.get("errorCode")
            rate_limited = "access rate" in message.lower()
            if rate_limited and attempt < self._max_attempts:
                self._sleep(self._retry_backoff * 2 ** (attempt - 1))
                continue
            raise AngelOneError(message, str(code) if code else None)
        raise AssertionError("unreachable: loop always returns or raises")
