"""Positions and P&L with average-cost accounting (PHASE-07 §6.4.3). Fills are the only input, so
replaying the same fills always gives the same positions and P&L."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Position:
    symbol: str
    quantity: int = 0  # positive long, negative short
    average_cost: float = 0.0
    realised_pnl: float = 0.0

    def apply_fill(self, signed_quantity: int, price: float) -> Position:
        """Apply one fill: +qty for a buy, -qty for a sell. Reducing a position realises P&L at
        the average cost; growing it moves the average cost."""
        if signed_quantity == 0:
            return self
        if self.quantity == 0 or (self.quantity > 0) == (signed_quantity > 0):
            total_qty = self.quantity + signed_quantity
            cost = self.average_cost * abs(self.quantity) + price * abs(signed_quantity)
            return Position(self.symbol, total_qty, cost / abs(total_qty), self.realised_pnl)

        closing = min(abs(signed_quantity), abs(self.quantity))
        direction = 1 if self.quantity > 0 else -1
        realised = closing * (price - self.average_cost) * direction
        remaining = self.quantity + signed_quantity
        if remaining == 0:
            return Position(self.symbol, 0, 0.0, self.realised_pnl + realised)
        if (remaining > 0) == (self.quantity > 0):
            return Position(self.symbol, remaining, self.average_cost, self.realised_pnl + realised)
        # The fill flipped the position: the rest opens at the fill price.
        return Position(self.symbol, remaining, price, self.realised_pnl + realised)

    def unrealised_pnl(self, mark: float) -> float:
        return self.quantity * (mark - self.average_cost)

    def value(self, mark: float) -> float:
        return self.quantity * mark


def portfolio_pnl(positions: list[Position], marks: dict[str, float]) -> tuple[float, float]:
    """(realised, unrealised) across all positions. A missing mark counts as no unrealised P&L,
    and the caller should treat that as a data problem rather than a zero."""
    realised = sum(p.realised_pnl for p in positions)
    unrealised = sum(p.unrealised_pnl(marks[p.symbol]) for p in positions if p.symbol in marks)
    return realised, unrealised
