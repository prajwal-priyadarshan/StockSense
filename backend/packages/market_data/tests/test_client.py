from datetime import date
from typing import Any

import pytest
import requests
from SmartApi.smartExceptions import DataException
from stocksense_market_data.angelone import AngelOneClient, AngelOneError

RELIANCE = {
    "token": "2885",
    "symbol": "RELIANCE-EQ",
    "name": "RELIANCE",
    "lotsize": "1",
    "instrumenttype": "",
    "exch_seg": "NSE",
    "tick_size": "10.000000",
}
INDEX = {**RELIANCE, "token": "99926000", "symbol": "Nifty 50", "instrumenttype": "AMXIDX"}


class FakeSmart:
    def __init__(self, responses: list[Any]) -> None:
        self._responses = list(responses)
        self.requests: list[dict[str, Any]] = []

    def getCandleData(self, params: dict[str, Any]) -> dict[str, Any]:  # noqa: N802
        self.requests.append(dict(params))
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def _client(smart: FakeSmart, sleeps: list[float] | None = None) -> AngelOneClient:
    log = sleeps if sleeps is not None else []
    return AngelOneClient(
        smart,
        scrip_master_fetcher=lambda: [RELIANCE, INDEX],
        sleep=log.append,
        request_interval_seconds=0.4,
    )


def test_instruments_returns_only_nse_equities() -> None:
    rows = _client(FakeSmart([])).instruments("NSE")
    assert [row["tradingsymbol"] for row in rows] == ["RELIANCE"]


def test_instruments_rejects_other_exchanges() -> None:
    with pytest.raises(ValueError, match="NSE cash equities only"):
        _client(FakeSmart([])).instruments("BSE")


def test_historical_data_builds_request_and_maps_candles() -> None:
    smart = FakeSmart(
        [{"status": True, "data": [["2026-09-01T09:15:00+0530", 10, 11, 9, 10.5, 100]]}]
    )
    sleeps: list[float] = []
    candles = _client(smart, sleeps).historical_data(
        2885, date(2026, 9, 1), date(2026, 9, 2), "minute"
    )

    assert smart.requests == [
        {
            "exchange": "NSE",
            "symboltoken": "2885",
            "interval": "ONE_MINUTE",
            "fromdate": "2026-09-01 09:15",
            "todate": "2026-09-02 15:30",
        }
    ]
    assert len(candles) == 1
    assert candles[0]["close"] == 10.5
    assert sleeps == [0.4]  # throttled after the call to stay under ~3 req/s


def test_historical_data_with_no_candles_returns_empty_list() -> None:
    smart = FakeSmart([{"status": True, "data": None}])
    assert _client(smart).historical_data(2885, date(2026, 9, 1), date(2026, 9, 1), "day") == []


def test_rate_limit_rejection_is_retried_with_backoff() -> None:
    smart = FakeSmart(
        [
            {"status": False, "message": "Access denied because of exceeding access rate"},
            {"status": True, "data": [["2026-09-01T00:00:00+0530", 1, 2, 0.5, 1.5, 10]]},
        ]
    )
    sleeps: list[float] = []
    candles = _client(smart, sleeps).historical_data(
        2885, date(2026, 9, 1), date(2026, 9, 1), "day"
    )

    assert len(candles) == 1
    assert len(smart.requests) == 2
    assert 1.0 in sleeps  # backoff before the retry


def test_persistent_rate_limit_eventually_raises() -> None:
    limited = {"status": False, "message": "exceeding access rate", "errorcode": "AB1004"}
    smart = FakeSmart([limited, limited, limited])
    with pytest.raises(AngelOneError, match="AB1004"):
        _client(smart).historical_data(2885, date(2026, 9, 1), date(2026, 9, 1), "day")
    assert len(smart.requests) == 3


def test_data_exception_rate_limit_is_retried_with_backoff() -> None:
    # The SDK raises DataException (unparseable JSON) rather than returning {"status": False, ...}
    # for this rejection, so it needs its own retry path.
    smart = FakeSmart(
        [
            DataException(
                "Couldn't parse the JSON response received from the server: "
                "b'Access denied because of exceeding access rate'"
            ),
            {"status": True, "data": [["2026-09-01T00:00:00+0530", 1, 2, 0.5, 1.5, 10]]},
        ]
    )
    sleeps: list[float] = []
    candles = _client(smart, sleeps).historical_data(
        2885, date(2026, 9, 1), date(2026, 9, 1), "day"
    )

    assert len(candles) == 1
    assert len(smart.requests) == 2
    assert 1.0 in sleeps  # backoff before the retry


def test_persistent_data_exception_rate_limit_eventually_raises() -> None:
    limited = DataException("Access denied because of exceeding access rate")
    smart = FakeSmart([limited, limited, limited])
    with pytest.raises(AngelOneError, match="access rate"):
        _client(smart).historical_data(2885, date(2026, 9, 1), date(2026, 9, 1), "day")
    assert len(smart.requests) == 3


def test_other_data_exceptions_are_not_retried() -> None:
    smart = FakeSmart([DataException("Some other backend failure")])
    with pytest.raises(AngelOneError, match="Some other backend failure"):
        _client(smart).historical_data(2885, date(2026, 9, 1), date(2026, 9, 1), "day")
    assert len(smart.requests) == 1


def test_other_api_errors_are_not_retried() -> None:
    smart = FakeSmart([{"status": False, "message": "Invalid Token", "errorCode": "AG8001"}])
    with pytest.raises(AngelOneError, match="Invalid Token") as exc_info:
        _client(smart).historical_data(2885, date(2026, 9, 1), date(2026, 9, 1), "day")
    assert exc_info.value.error_code == "AG8001"
    assert len(smart.requests) == 1


def test_network_timeout_is_retried() -> None:
    smart = FakeSmart(
        [
            requests.exceptions.ReadTimeout("slow"),
            {"status": True, "data": [["2026-09-01T00:00:00+0530", 1, 2, 0.5, 1.5, 10]]},
        ]
    )
    candles = _client(smart).historical_data(2885, date(2026, 9, 1), date(2026, 9, 1), "day")
    assert len(candles) == 1
    assert len(smart.requests) == 2


def test_persistent_network_timeout_raises_angel_error() -> None:
    timeout = requests.exceptions.ReadTimeout("slow")
    smart = FakeSmart([timeout, timeout, timeout])
    with pytest.raises(AngelOneError, match="network error"):
        _client(smart).historical_data(2885, date(2026, 9, 1), date(2026, 9, 1), "day")
    assert len(smart.requests) == 3
