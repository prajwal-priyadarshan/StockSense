from datetime import UTC, datetime, timedelta

from stocksense_domain import Bar, Symbol
from stocksense_replay.slippage_report import (
    render_slippage_markdown,
    sample_slippage_vs_quotes,
)

SYMBOL = Symbol("INFY")


def _bar(
    day_offset: int, *, open_: float, high: float, low: float, close: float, volume: int
) -> Bar:
    start = datetime(2026, 9, 1, 3, 45, tzinfo=UTC) + timedelta(days=day_offset)
    return Bar(
        symbol=SYMBOL,
        bar_start=start,
        bar_end=start + timedelta(minutes=1),
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=volume,
    )


def _flat_bars(n: int, *, volume: int = 1_000_000) -> list[Bar]:
    return [
        _bar(i, open_=100.0, high=101.0, low=99.0, close=100.0, volume=volume) for i in range(n)
    ]


def test_sample_slippage_vs_quotes_produces_a_buy_and_a_sell_sample_per_eligible_day() -> None:
    bars = _flat_bars(25)  # 20-day window + several days to sample from
    samples = sample_slippage_vs_quotes({"INFY": bars})
    sides = {s.side for s in samples}
    assert sides == {"buy", "sell"}
    assert all(s.symbol == "INFY" for s in samples)
    assert all(s.simulated_slippage_bps >= 0 for s in samples)


def test_a_buy_fills_above_the_reference_and_a_sell_fills_below_it() -> None:
    bars = _flat_bars(25)
    samples = sample_slippage_vs_quotes({"INFY": bars})
    buy = next(s for s in samples if s.side == "buy")
    sell = next(s for s in samples if s.side == "sell")
    assert buy.simulated_fill_price > buy.reference_price
    assert sell.simulated_fill_price < sell.reference_price


def test_too_little_history_produces_no_samples() -> None:
    bars = _flat_bars(10)  # fewer than the 20-day window
    assert sample_slippage_vs_quotes({"INFY": bars}) == []


def test_render_slippage_markdown_handles_no_samples() -> None:
    markdown = render_slippage_markdown([], symbols=0)
    assert "No (symbol, day) pair" in markdown


def test_render_slippage_markdown_summarises_real_samples() -> None:
    bars = _flat_bars(25)
    samples = sample_slippage_vs_quotes({"INFY": bars})
    markdown = render_slippage_markdown(samples, symbols=1)
    assert "slippage-versus-quotes report" in markdown
    assert "Mean" in markdown and "Median" in markdown
