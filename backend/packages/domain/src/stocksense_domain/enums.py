"""Core enums shared across StockSense services."""

from __future__ import annotations

from enum import StrEnum


class Horizon(StrEnum):
    """Forecast horizons, fixed by ADR-0007."""

    INTRADAY = "intraday"
    D1 = "1d"
    D5 = "5d"
    D20 = "20d"


class Scenario(StrEnum):
    """Scenario outcomes per horizon, fixed by ADR-0007."""

    RERATE = "rerate"
    RANGE = "range"
    DERATE = "derate"


class MarketSessionState(StrEnum):
    """NSE equity trading session state, per docs/research/exchange-data.md (V14)."""

    CLOSED = "closed"
    PRE_OPEN = "pre_open"
    NORMAL = "normal"
    CLOSING = "closing"
    POST_CLOSE = "post_close"
