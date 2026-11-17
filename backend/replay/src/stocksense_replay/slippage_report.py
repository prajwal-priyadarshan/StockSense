"""Compares the simulated broker's slippage model against realised quotes (PHASE-07 §16
2026-10-13: "the slippage-versus-quotes report") - the comparison
`stocksense_trading.simbroker`'s own module docstring anticipates ("its fills show how the
policy behaves under the assumed costs, not what a live broker would do, which is why the model
is compared with observed quotes in the paper report").

Independent of whether the trading policy proposes anything (as of this writing it does not -
see `trading_sim.run_trading_replay`'s finding that no belief clears the entry threshold): for
every (symbol, day) with enough history for a 20-day average-volume window, this simulates what
a 1-lot buy and a 1-lot sell would have filled at against that day's close, and compares the
model's assumed slippage (basis points from the reference price) against the realised
high-low range of the *next* session (also in basis points). This is not a claim that the
simulated fill is "correct" - just whether the model's assumed cost is a plausible order of
magnitude next to what the market actually did the next session.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time

from stocksense_domain import Bar
from stocksense_trading.simbroker import Market, SimBroker

AVERAGE_VOLUME_WINDOW = 20
BAND_PCT = 0.20


@dataclass(frozen=True)
class SlippageSample:
    symbol: str
    day: date
    side: str
    reference_price: float
    simulated_fill_price: float
    simulated_slippage_bps: float
    next_session_range_bps: float


def sample_slippage_vs_quotes(
    bars_by_symbol: Mapping[str, Sequence[Bar]],
    *,
    broker: SimBroker | None = None,
    quantity: int = 1,
    average_volume_window: int = AVERAGE_VOLUME_WINDOW,
) -> list[SlippageSample]:
    bro = broker or SimBroker()
    samples: list[SlippageSample] = []
    for symbol, bars in bars_by_symbol.items():
        if len(bars) <= average_volume_window + 1:
            continue
        for idx in range(average_volume_window, len(bars) - 1):
            window = bars[idx - average_volume_window : idx]
            average_volume = sum(b.volume for b in window) / len(window)
            reference = bars[idx].close
            if reference <= 0 or average_volume <= 0:
                continue
            next_bar = bars[idx + 1]
            next_range_bps = (
                (next_bar.high - next_bar.low) / next_bar.open * 10_000
                if next_bar.open > 0
                else 0.0
            )
            market = Market(
                last_price=reference,
                average_volume=average_volume,
                lot_size=1,
                tick_size=0.05,
                band_low=reference * (1 - BAND_PCT),
                band_high=reference * (1 + BAND_PCT),
                session_time=time(9, 30),
            )
            for side in ("buy", "sell"):
                response = bro.place_order(
                    side=side, quantity=quantity, limit_price=None, market=market
                )
                if response.average_price is None:
                    continue
                slippage_bps = abs(response.average_price - reference) / reference * 10_000
                samples.append(
                    SlippageSample(
                        symbol=symbol,
                        day=bars[idx].bar_start.date(),
                        side=side,
                        reference_price=reference,
                        simulated_fill_price=response.average_price,
                        simulated_slippage_bps=slippage_bps,
                        next_session_range_bps=next_range_bps,
                    )
                )
    return samples


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round(pct * (len(ordered) - 1)))))
    return ordered[idx]


def render_slippage_markdown(samples: Sequence[SlippageSample], *, symbols: int) -> str:
    slip = [s.simulated_slippage_bps for s in samples]
    ranges = [s.next_session_range_bps for s in samples]
    lines = [
        "# StockSense slippage-versus-quotes report",
        "",
        f"Simulated 1-lot buy/sell fills against {len(samples)} (symbol, day) samples across "
        f"{symbols} symbols, compared with the realised next-session high-low range from the "
        "same historical daily bars. Not a claim the simulated price is correct - a sanity check "
        "that the slippage model's assumed cost is the right order of magnitude.",
        "",
        "| Metric | Simulated slippage (bps) | Next-session range (bps) |",
        "|---|---:|---:|",
        f"| Mean | {_mean(slip):.2f} | {_mean(ranges):.2f} |",
        f"| Median (p50) | {_percentile(slip, 0.5):.2f} | {_percentile(ranges, 0.5):.2f} |",
        f"| p90 | {_percentile(slip, 0.9):.2f} | {_percentile(ranges, 0.9):.2f} |",
        "",
    ]
    if not samples:
        lines.append("No (symbol, day) pair had enough history for the average-volume window.")
        return "\n".join(lines) + "\n"
    slip_median = _percentile(slip, 0.5)
    range_median = _percentile(ranges, 0.5)
    if slip_median > range_median:
        lines.append(
            f"The model's median assumed slippage ({slip_median:.2f} bps) is **larger** than "
            f"the median realised next-session range ({range_median:.2f} bps) - the model may be "
            "pessimistic (overstating cost) relative to how much these symbols actually moved."
        )
    else:
        lines.append(
            f"The model's median assumed slippage ({slip_median:.2f} bps) is **smaller** than "
            f"the median realised next-session range ({range_median:.2f} bps) - plausible, since "
            "slippage should ordinarily be a fraction of a session's full trading range."
        )
    return "\n".join(lines) + "\n"


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0
