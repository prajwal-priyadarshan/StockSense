"""A simulated broker (TRD §13, PHASE-07 §6.4.2). It fills against the quote it is given, applies
a slippage model and a latency model, splits large orders into partial fills against volume, and
rejects orders that a real exchange would reject (lot size, tick size, price band, session).

It is a simulation. Its fills show how the policy behaves under the assumed costs, not what a live
broker would do, which is why the model is compared with observed quotes in the paper report.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import time
from typing import Literal

Side = Literal["buy", "sell"]
Status = Literal["filled", "partially_filled", "rejected", "open"]


@dataclass(frozen=True)
class SlippageModel:
    half_spread_bps: float = 5.0  # crossing the spread costs half the quoted spread
    impact_bps_per_pct_adv: float = 2.0  # extra cost per percent of average volume traded

    def price(self, reference: float, side: Side, quantity: int, average_volume: float) -> float:
        participation_pct = 100.0 * quantity / average_volume if average_volume > 0 else 100.0
        cost_bps = self.half_spread_bps + self.impact_bps_per_pct_adv * participation_pct
        factor = 1 + cost_bps / 10_000 if side == "buy" else 1 - cost_bps / 10_000
        return reference * factor


@dataclass(frozen=True)
class LatencyModel:
    base_ms: float = 50.0
    per_100_shares_ms: float = 1.0

    def milliseconds(self, quantity: int) -> float:
        return self.base_ms + self.per_100_shares_ms * quantity / 100


@dataclass(frozen=True)
class Market:
    last_price: float
    average_volume: float
    lot_size: int
    tick_size: float
    band_low: float
    band_high: float
    session_time: time
    session_open: time = time(9, 15)
    session_close: time = time(15, 30)


@dataclass(frozen=True)
class Fill:
    quantity: int
    price: float
    latency_ms: float


@dataclass(frozen=True)
class BrokerResponse:
    status: Status
    filled_quantity: int
    average_price: float | None
    fills: tuple[Fill, ...]
    reason: str = ""


class SimBroker:
    def __init__(
        self,
        *,
        slippage: SlippageModel | None = None,
        latency: LatencyModel | None = None,
        max_participation_pct: float = 10.0,
    ) -> None:
        self._slippage = slippage or SlippageModel()
        self._latency = latency or LatencyModel()
        self._max_participation_pct = max_participation_pct

    def place_order(
        self,
        *,
        side: Side,
        quantity: int,
        limit_price: float | None,
        market: Market,
    ) -> BrokerResponse:
        reject = _validate(side, quantity, limit_price, market)
        if reject:
            return BrokerResponse("rejected", 0, None, (), reject)

        reference = market.last_price
        if limit_price is not None:
            crosses = (side == "buy" and reference <= limit_price) or (
                side == "sell" and reference >= limit_price
            )
            if not crosses:
                return BrokerResponse("open", 0, None, (), "limit not reached")

        cap = max(
            market.lot_size,
            int(math.floor(market.average_volume * self._max_participation_pct / 100)),
        )
        filled = min(quantity, cap)
        price = self._slippage.price(reference, side, filled, market.average_volume)
        if limit_price is not None:
            price = min(price, limit_price) if side == "buy" else max(price, limit_price)
        price = _round_to_tick(price, market.tick_size)
        latency = self._latency.milliseconds(filled)
        fill = Fill(filled, price, latency)
        if filled < quantity:
            return BrokerResponse("partially_filled", filled, price, (fill,), "volume cap")
        return BrokerResponse("filled", filled, price, (fill,))


def _validate(side: Side, quantity: int, limit_price: float | None, m: Market) -> str:
    if side not in ("buy", "sell"):
        return "unknown side"
    if quantity <= 0:
        return "quantity must be positive"
    if quantity % m.lot_size != 0:
        return f"quantity {quantity} is not a multiple of the lot size {m.lot_size}"
    if limit_price is not None:
        ticks = limit_price / m.tick_size
        if abs(ticks - round(ticks)) > 1e-6:
            return f"limit price {limit_price} is not a multiple of the tick size {m.tick_size}"
        if not m.band_low <= limit_price <= m.band_high:
            return f"limit price {limit_price} is outside the price band"
    if not (m.session_open <= m.session_time < m.session_close):
        return "the session is closed"
    return ""


def _round_to_tick(price: float, tick: float) -> float:
    return round(round(price / tick) * tick, 2)
