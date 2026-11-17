"""Walk-forward simulation of the trading pipeline - policy, Risk Warden, simulated broker - over
historical beliefs and bars (PHASE-07 §16 2026-10-13: "the replay trading simulation").

Pure logic: every input is already-loaded data (belief rows, forecast quantiles, daily bars), no
Postgres access here, so this is deterministic and unit-testable. The caller
(`backend/scripts/run_trading_replay`) is what reads the ledger.

Uses the live `TradingPolicy` unchanged - the entry/exit thresholds are not lowered to produce
trades, the same restraint the live paper report (`replay/reports/paper-2026-10-07.md`) already
recorded. A day whose belief does not clear the policy's threshold proposes nothing, honestly.

Execution is simplified relative to the live system: a proposal issued from day `d`'s belief
executes at day `d + 1`'s open (the next session's open, approximating `NEXT_SESSION_OPEN` from
`stocksense_auditor.trading_job` without needing intraday session timestamps this backtest
doesn't have), and sector/F&O-ban/circuit-band inputs use the same placeholders the live
`propose_trades` job uses until that data is loaded (each symbol its own sector, no F&O ban, the
circuit band at +/-20% of the prior close).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, time
from typing import Any

from stocksense_trading.policy import PolicyProposal, TradingPolicy, propose
from stocksense_trading.positions import Position, portfolio_pnl
from stocksense_trading.risk import PortfolioContext, Proposal, RiskLimits, approved, evaluate_all
from stocksense_trading.simbroker import Market, SimBroker

NEXT_SESSION_OPEN = time(9, 30)
CIRCUIT_BAND = 0.20
LOT_SIZE = 1
TICK_SIZE = 0.05


@dataclass(frozen=True)
class SymbolBars:
    dates: tuple[date, ...]
    opens: tuple[float, ...]
    closes: tuple[float, ...]
    volumes: tuple[float, ...]

    def index_of(self, day: date) -> int | None:
        try:
            return self.dates.index(day)
        except ValueError:
            return None

    def average_volume(self, idx: int, window: int = 20) -> float:
        start = max(0, idx - window)
        values = self.volumes[start:idx] or self.volumes[start : idx + 1]
        return sum(values) / len(values) if values else 0.0


@dataclass(frozen=True)
class SimulatedTrade:
    symbol: str
    side: str
    issue_date: date
    execution_date: date | None
    quantity: int
    fill_price: float | None
    status: str  # "filled", "partially_filled", "rejected", "open", "risk_rejected", "no_next_bar"
    reason: str = ""


@dataclass
class ReplayResult:
    trades: list[SimulatedTrade] = field(default_factory=list)
    realised_pnl: float = 0.0
    unrealised_pnl: float = 0.0
    final_positions: dict[str, Position] = field(default_factory=dict)


def _proposal_to_risk_input(
    drafted: PolicyProposal, bars: SymbolBars, idx: int, no_edge: bool
) -> Proposal:
    previous_close = bars.closes[idx - 1] if idx > 0 else bars.closes[idx]
    return Proposal(
        symbol=drafted.symbol,
        side=drafted.side,  # type: ignore[arg-type]
        quantity=drafted.quantity,
        limit_price=drafted.limit_price,
        last_price=bars.closes[idx],
        notional=drafted.notional,
        sector=drafted.symbol,
        session_time=NEXT_SESSION_OPEN,
        in_fo_ban=False,
        circuit_low=previous_close * (1 - CIRCUIT_BAND),
        circuit_high=previous_close * (1 + CIRCUIT_BAND),
        average_volume=bars.average_volume(idx),
        lot_size=LOT_SIZE,
        belief_actionable=not no_edge,
        belief_scenario="rerate" if drafted.side == "buy" else "derate",
    )


def run_trading_replay(
    beliefs_by_day: Mapping[date, Sequence[Mapping[str, Any]]],
    quantiles_by_key: Mapping[tuple[str, date], Mapping[float, float]],
    bars_by_symbol: Mapping[str, SymbolBars],
    *,
    policy: TradingPolicy | None = None,
    limits: RiskLimits | None = None,
    broker: SimBroker | None = None,
) -> ReplayResult:
    """`beliefs_by_day[d]` is every belief issued on day `d` (any horizon the policy accepts);
    `quantiles_by_key[(symbol, issue_date)]` is that symbol's belief_v1 forecast quantiles for
    the policy's horizon, issued the same day."""
    pol = policy or TradingPolicy()
    lim = limits or RiskLimits()
    bro = broker or SimBroker()
    result = ReplayResult()
    positions: dict[str, Position] = {}

    for issue_date in sorted(beliefs_by_day):
        for belief in beliefs_by_day[issue_date]:
            symbol = str(belief["symbol"])
            bars = bars_by_symbol.get(symbol)
            if bars is None:
                continue
            idx = bars.index_of(issue_date)
            if idx is None:
                continue
            quantiles = quantiles_by_key.get((symbol, issue_date))
            if quantiles is None:
                continue
            holding = positions.get(symbol, Position(symbol)).quantity
            drafted = propose(
                policy=pol,
                belief=belief,
                quantiles=quantiles,
                last_price=bars.closes[idx],
                lot_size=LOT_SIZE,
                holding=holding,
            )
            if drafted is None:
                continue

            risk_results = evaluate_all(
                _proposal_to_risk_input(drafted, bars, idx, bool(belief.get("no_edge"))),
                PortfolioContext(),
                lim,
            )
            if not approved(risk_results):
                result.trades.append(
                    SimulatedTrade(
                        symbol,
                        drafted.side,
                        issue_date,
                        None,
                        drafted.quantity,
                        None,
                        "risk_rejected",
                        "; ".join(r.message for r in risk_results if not r.passed),
                    )
                )
                continue

            if idx + 1 >= len(bars.dates):
                result.trades.append(
                    SimulatedTrade(
                        symbol,
                        drafted.side,
                        issue_date,
                        None,
                        drafted.quantity,
                        None,
                        "no_next_bar",
                        "no later session to execute against",
                    )
                )
                continue
            execution_date = bars.dates[idx + 1]
            market = Market(
                last_price=bars.opens[idx + 1],
                average_volume=bars.average_volume(idx + 1),
                lot_size=LOT_SIZE,
                tick_size=TICK_SIZE,
                band_low=bars.closes[idx] * (1 - CIRCUIT_BAND),
                band_high=bars.closes[idx] * (1 + CIRCUIT_BAND),
                session_time=NEXT_SESSION_OPEN,
            )
            response = bro.place_order(
                side=drafted.side,  # type: ignore[arg-type]
                quantity=drafted.quantity,
                limit_price=drafted.limit_price,
                market=market,
            )
            result.trades.append(
                SimulatedTrade(
                    symbol,
                    drafted.side,
                    issue_date,
                    execution_date,
                    response.filled_quantity,
                    response.average_price,
                    response.status,
                    response.reason,
                )
            )
            if response.filled_quantity > 0 and response.average_price is not None:
                signed = (
                    response.filled_quantity if drafted.side == "buy" else -response.filled_quantity
                )
                current = positions.get(symbol, Position(symbol))
                positions[symbol] = current.apply_fill(signed, response.average_price)

    marks = {
        symbol: bars.closes[-1]
        for symbol, bars in bars_by_symbol.items()
        if symbol in positions and positions[symbol].quantity != 0
    }
    realised, unrealised = portfolio_pnl(list(positions.values()), marks)
    result.realised_pnl = realised
    result.unrealised_pnl = unrealised
    result.final_positions = positions
    return result
