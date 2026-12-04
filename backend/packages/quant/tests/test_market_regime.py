import math
import random
from datetime import date, timedelta

from stocksense_quant.market_regime import current_regime, market_returns


def _closes(vols: list[float], symbols: int = 12, seed: int = 3) -> dict[str, dict[date, float]]:
    """A market whose daily volatility on session i is vols[i], shared by every symbol."""
    rng = random.Random(seed)
    days = [date(2025, 1, 1) + timedelta(days=i) for i in range(len(vols) + 1)]
    common = [rng.gauss(0.0, v) for v in vols]
    out: dict[str, dict[date, float]] = {}
    for s in range(symbols):
        price, series = 100.0, {days[0]: 100.0}
        for day, move, vol in zip(days[1:], common, vols, strict=True):
            price *= math.exp(move + rng.gauss(0.0, vol * 0.2))
            series[day] = price
        out[f"S{s}"] = series
    return out


CALM, WILD = 0.006, 0.025


def test_a_volatile_stretch_at_the_end_reads_as_volatile_and_a_quiet_one_as_calm() -> None:
    vols = [CALM] * 120 + [WILD] * 60 + [CALM] * 80 + [WILD] * 40
    closes = _closes(vols)
    days = sorted(closes["S0"])
    end = current_regime(closes, days[-1])
    quiet = current_regime(closes, days[255])
    assert end is not None and end.label == "volatile" and end.probability > 0.8
    assert quiet is not None and quiet.label == "calm"
    assert end.annualised_vol > quiet.annualised_vol


def test_the_answer_for_a_day_ignores_everything_after_it() -> None:
    closes = _closes([CALM] * 150 + [WILD] * 60)
    day = sorted(closes["S0"])[160]
    truncated = {s: {d: c for d, c in v.items() if d <= day} for s, v in closes.items()}
    assert current_regime(closes, day) == current_regime(truncated, day)


def test_too_little_history_or_too_few_symbols_gives_no_regime() -> None:
    assert current_regime(_closes([CALM] * 100), date(2030, 1, 1)) is None
    assert market_returns(_closes([CALM] * 10, symbols=5), date(2030, 1, 1)) == []


def test_an_unadjusted_split_does_not_count_as_a_market_move() -> None:
    closes = _closes([CALM] * 40)
    days = sorted(closes["S0"])
    before = dict(market_returns(closes, days[-1]))[days[30]]
    closes["S0"] = {d: (c / 2 if d >= days[30] else c) for d, c in closes["S0"].items()}
    after = dict(market_returns(closes, days[-1]))[days[30]]
    assert abs(after - before) < 0.002  # the halved stock is left out of that session
