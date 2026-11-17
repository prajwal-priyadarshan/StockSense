from datetime import date

from stocksense_replay.trading_sim import SymbolBars, run_trading_replay
from stocksense_trading.policy import TradingPolicy
from stocksense_trading.risk import RiskLimits

# Risk Warden's sector-concentration limit compares a new position against total portfolio
# value (PortfolioContext.sector_values); starting from an empty portfolio, any single position
# is trivially "100% of gross exposure". These tests are about the simulation's wiring (fills,
# P&L, next-bar execution), not Risk Warden's own limits (which packages/trading/tests already
# covers thoroughly), so the sector cap is relaxed here.
_PERMISSIVE_LIMITS = RiskLimits(max_sector_pct=1.0)

D0 = date(2026, 10, 1)
D1 = date(2026, 10, 2)
D2 = date(2026, 10, 3)


def _bars() -> SymbolBars:
    # 25 days of flat, boring history so average_volume is well-defined, then the two days the
    # test actually cares about.
    dates = tuple(date(2026, 9, d) for d in range(1, 26)) + (D0, D1, D2)
    # D1 opens slightly below D0's close so a buy limit at D0's close price actually crosses.
    opens = tuple(100.0 for _ in range(25)) + (100.0, 99.5, 102.0)
    closes = tuple(100.0 for _ in range(25)) + (100.0, 101.0, 102.0)
    # Large enough that a ~1000-share position never trips the 2% participation-rate limit.
    volumes = tuple(5_000_000.0 for _ in range(25)) + (5_000_000.0, 5_000_000.0, 5_000_000.0)
    return SymbolBars(dates=dates, opens=opens, closes=closes, volumes=volumes)


def _belief(rerate: float, derate: float, no_edge: bool = False) -> dict[str, object]:
    return {
        "symbol": "INFY",
        "horizon": 5,
        "issue_date": D0,
        "probabilities": {"rerate": rerate, "range": 1 - rerate - derate, "derate": derate},
        "total_weight": 1.0,
        "top_keys": [],
        "no_edge": no_edge,
        "no_edge_reasons": [],
        "challenges": [],
    }


QUANTILES = {0.1: -0.05, 0.5: 0.0, 0.9: 0.05}


def test_a_belief_clearing_the_entry_threshold_opens_a_position_at_the_next_open() -> None:
    result = run_trading_replay(
        beliefs_by_day={D0: [_belief(rerate=0.9, derate=0.02)]},
        quantiles_by_key={("INFY", D0): QUANTILES},
        bars_by_symbol={"INFY": _bars()},
        limits=_PERMISSIVE_LIMITS,
    )
    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade.side == "buy"
    assert trade.issue_date == D0
    assert trade.execution_date == D1
    assert trade.status in ("filled", "partially_filled")
    assert trade.fill_price is not None
    assert trade.fill_price > 99.5  # a buy fills above the reference price (slippage)
    assert trade.fill_price <= 100.0  # ... but never above the limit price
    assert result.final_positions["INFY"].quantity == trade.quantity


def test_a_belief_below_the_entry_threshold_proposes_nothing() -> None:
    result = run_trading_replay(
        beliefs_by_day={D0: [_belief(rerate=0.1, derate=0.05)]},  # below the 0.55 default
        quantiles_by_key={("INFY", D0): QUANTILES},
        bars_by_symbol={"INFY": _bars()},
    )
    assert result.trades == []
    assert result.final_positions == {}


def test_a_no_edge_belief_proposes_nothing_even_if_probabilities_would_otherwise_qualify() -> None:
    # stocksense_trading.policy.propose() itself refuses a no-edge belief before any risk check
    # runs - there is no proposal for the Risk Warden to reject here, just nothing drafted.
    result = run_trading_replay(
        beliefs_by_day={D0: [_belief(rerate=0.9, derate=0.02, no_edge=True)]},
        quantiles_by_key={("INFY", D0): QUANTILES},
        bars_by_symbol={"INFY": _bars()},
    )
    assert result.trades == []
    assert result.final_positions == {}


def test_no_quantiles_for_the_issue_date_skips_the_symbol_without_error() -> None:
    result = run_trading_replay(
        beliefs_by_day={D0: [_belief(rerate=0.9, derate=0.02)]},
        quantiles_by_key={},  # nothing for ("INFY", D0)
        bars_by_symbol={"INFY": _bars()},
    )
    assert result.trades == []


def test_a_proposal_on_the_last_available_bar_has_no_next_session_to_execute_against() -> None:
    bars = _bars()
    last_day = bars.dates[-1]
    result = run_trading_replay(
        beliefs_by_day={last_day: [{**_belief(rerate=0.9, derate=0.02), "issue_date": last_day}]},
        quantiles_by_key={("INFY", last_day): QUANTILES},
        bars_by_symbol={"INFY": bars},
        limits=_PERMISSIVE_LIMITS,
    )
    assert len(result.trades) == 1
    assert result.trades[0].status == "no_next_bar"


def test_the_live_policy_default_threshold_is_used_unless_overridden() -> None:
    # 0.5 is above the old implicit assumption but below the real default (0.55) - must not trade.
    result = run_trading_replay(
        beliefs_by_day={D0: [_belief(rerate=0.5, derate=0.02)]},
        quantiles_by_key={("INFY", D0): QUANTILES},
        bars_by_symbol={"INFY": _bars()},
        policy=TradingPolicy(),
    )
    assert result.trades == []
