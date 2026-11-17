"""The Risk Warden (TRD §12, PHASE-07 §6.3). Every rule is a separate function that returns a
result with the observed value and the limit, so a rejection always says why. Rules never throw on
bad input: a missing input is a failed check with a message, which is the safe default."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import time
from typing import Literal

from stocksense_observability.metrics import counter

risk_rejections_total = counter("risk_rejections", "Risk Warden rule failures, by rule", ["rule"])

Side = Literal["buy", "sell"]


@dataclass(frozen=True)
class RuleResult:
    rule: str
    passed: bool
    observed: float | str | None
    limit: float | str | None
    message: str


@dataclass(frozen=True)
class RiskLimits:
    max_position_value: float = 200_000.0
    max_gross_exposure: float = 1_000_000.0
    max_sector_pct: float = 0.35
    max_daily_loss: float = 25_000.0
    max_orders_per_minute: int = 10
    circuit_proximity_pct: float = 0.02
    max_participation_pct: float = 0.02  # quantity as a share of recent average volume
    price_band_pct: float = 0.05  # a limit price may sit this far from the last price
    duplicate_window_seconds: int = 60
    session_open: time = time(9, 15)
    session_close: time = time(15, 30)


@dataclass(frozen=True)
class Proposal:
    symbol: str
    side: Side
    quantity: int
    limit_price: float
    last_price: float
    notional: float
    sector: str
    session_time: time
    in_fo_ban: bool
    circuit_low: float
    circuit_high: float
    average_volume: float
    lot_size: int
    belief_actionable: bool
    belief_scenario: str


@dataclass(frozen=True)
class PortfolioContext:
    position_values: Mapping[str, float] = field(default_factory=dict)
    sector_values: Mapping[str, float] = field(default_factory=dict)
    daily_pnl: float = 0.0
    orders_last_minute: int = 0
    recent_duplicates: int = 0  # matching symbol, side and quantity inside the window


def _result(
    rule: str,
    passed: bool,
    observed: float | str | None,
    limit: float | str | None,
    message: str,
) -> RuleResult:
    return RuleResult(rule, passed, observed, limit, message)


def max_position_value(p: Proposal, ctx: PortfolioContext, lim: RiskLimits) -> RuleResult:
    current = ctx.position_values.get(p.symbol, 0.0)
    sign = 1.0 if p.side == "buy" else -1.0
    after = abs(current + sign * p.notional)
    return _result(
        "max_position_value",
        after <= lim.max_position_value,
        round(after, 2),
        lim.max_position_value,
        f"position value would be {after:,.0f} against a limit of {lim.max_position_value:,.0f}",
    )


def max_gross_exposure(p: Proposal, ctx: PortfolioContext, lim: RiskLimits) -> RuleResult:
    gross = sum(abs(v) for v in ctx.position_values.values()) + p.notional
    return _result(
        "max_gross_exposure",
        gross <= lim.max_gross_exposure,
        round(gross, 2),
        lim.max_gross_exposure,
        f"gross exposure would be {gross:,.0f} against a limit of {lim.max_gross_exposure:,.0f}",
    )


def max_sector_exposure(p: Proposal, ctx: PortfolioContext, lim: RiskLimits) -> RuleResult:
    gross = sum(abs(v) for v in ctx.position_values.values()) + p.notional
    sector_value = ctx.sector_values.get(p.sector, 0.0) + p.notional
    share = sector_value / gross if gross > 0 else 0.0
    return _result(
        "max_sector_exposure",
        share <= lim.max_sector_pct,
        round(share, 4),
        lim.max_sector_pct,
        f"{p.sector} would be {share:.1%} of gross exposure against a limit of "
        f"{lim.max_sector_pct:.0%}",
    )


def daily_loss(p: Proposal, ctx: PortfolioContext, lim: RiskLimits) -> RuleResult:
    return _result(
        "daily_loss",
        ctx.daily_pnl > -lim.max_daily_loss,
        round(ctx.daily_pnl, 2),
        -lim.max_daily_loss,
        f"today's realised plus unrealised P&L is {ctx.daily_pnl:,.0f}; a loss beyond "
        f"{lim.max_daily_loss:,.0f} triggers the kill switch",
    )


def order_rate(p: Proposal, ctx: PortfolioContext, lim: RiskLimits) -> RuleResult:
    return _result(
        "order_rate",
        ctx.orders_last_minute < lim.max_orders_per_minute,
        ctx.orders_last_minute,
        lim.max_orders_per_minute,
        f"{ctx.orders_last_minute} orders in the last minute against a limit of "
        f"{lim.max_orders_per_minute}",
    )


def fo_ban(p: Proposal, ctx: PortfolioContext, lim: RiskLimits) -> RuleResult:
    return _result(
        "fo_ban",
        not p.in_fo_ban,
        p.in_fo_ban,
        False,
        "symbol is in the F&O ban list" if p.in_fo_ban else "symbol is not in the F&O ban list",
    )


def circuit_proximity(p: Proposal, ctx: PortfolioContext, lim: RiskLimits) -> RuleResult:
    low_gap = (p.last_price - p.circuit_low) / p.last_price if p.last_price else 0.0
    high_gap = (p.circuit_high - p.last_price) / p.last_price if p.last_price else 0.0
    nearest = min(low_gap, high_gap)
    return _result(
        "circuit_proximity",
        nearest > lim.circuit_proximity_pct,
        round(nearest, 4),
        lim.circuit_proximity_pct,
        f"price is {nearest:.1%} from its circuit limit; the minimum is "
        f"{lim.circuit_proximity_pct:.0%}",
    )


def liquidity(p: Proposal, ctx: PortfolioContext, lim: RiskLimits) -> RuleResult:
    if p.average_volume <= 0:
        return _result("liquidity", False, 0.0, lim.max_participation_pct, "no recent volume")
    share = p.quantity / p.average_volume
    return _result(
        "liquidity",
        share <= lim.max_participation_pct,
        round(share, 6),
        lim.max_participation_pct,
        f"quantity is {share:.2%} of average daily volume; the limit is "
        f"{lim.max_participation_pct:.1%}",
    )


def market_status(p: Proposal, ctx: PortfolioContext, lim: RiskLimits) -> RuleResult:
    open_now = lim.session_open <= p.session_time < lim.session_close
    return _result(
        "market_status",
        open_now,
        p.session_time.isoformat(),
        f"{lim.session_open.isoformat()}-{lim.session_close.isoformat()}",
        "inside the trading session" if open_now else "outside the trading session",
    )


def price_band(p: Proposal, ctx: PortfolioContext, lim: RiskLimits) -> RuleResult:
    gap = abs(p.limit_price - p.last_price) / p.last_price if p.last_price else float("inf")
    return _result(
        "price_band",
        gap <= lim.price_band_pct,
        round(gap, 4),
        lim.price_band_pct,
        f"limit price is {gap:.1%} from the last price; the band is {lim.price_band_pct:.0%}",
    )


def duplicate_detection(p: Proposal, ctx: PortfolioContext, lim: RiskLimits) -> RuleResult:
    return _result(
        "duplicate_detection",
        ctx.recent_duplicates == 0,
        ctx.recent_duplicates,
        0,
        f"{ctx.recent_duplicates} identical order(s) inside the "
        f"{lim.duplicate_window_seconds}s window",
    )


def belief_consistency(p: Proposal, ctx: PortfolioContext, lim: RiskLimits) -> RuleResult:
    ok = p.belief_actionable and p.belief_scenario in {"rerate", "derate"}
    return _result(
        "belief_consistency",
        ok,
        p.belief_scenario,
        "actionable rerate or derate belief",
        "belief supports the trade" if ok else "belief is no-edge or does not support this side",
    )


RULES = (
    max_position_value,
    max_gross_exposure,
    max_sector_exposure,
    daily_loss,
    order_rate,
    fo_ban,
    circuit_proximity,
    liquidity,
    market_status,
    price_band,
    duplicate_detection,
    belief_consistency,
)


def evaluate_all(
    proposal: Proposal, ctx: PortfolioContext, limits: RiskLimits | None = None
) -> list[RuleResult]:
    """Every rule, every time. A rejection never short-circuits, so the audit shows all failures."""
    lim = limits or RiskLimits()
    results = [rule(proposal, ctx, lim) for rule in RULES]
    for result in results:
        if not result.passed:
            risk_rejections_total.labels(result.rule).inc()
    return results


def approved(results: Iterable[RuleResult]) -> bool:
    return all(r.passed for r in results)
