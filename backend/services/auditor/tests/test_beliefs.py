import math
import random
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from stocksense_auditor.beliefs import HORIZONS, build_history, labelled_sessions
from stocksense_belief.evidence import MIN_HISTORY


@dataclass(frozen=True)
class _Bar:
    bar_start: datetime
    open: float
    close: float
    volume: float


def _bars(n: int, seed: int = 0, shock_from: int | None = None) -> list[_Bar]:
    """Synthetic daily bars starting 2025-01-01. `shock_from` rewrites every bar from that index
    onward, which is how the point-in-time tests change the future without touching the past."""
    rng = random.Random(seed)
    price = 100.0
    out: list[_Bar] = []
    # The bars table stores IST midnight as 18:30 UTC on the previous day.
    start = datetime(2024, 12, 31, 18, 30, tzinfo=UTC)
    for i in range(n):
        price *= math.exp(rng.gauss(0.0004, 0.012))
        close = price
        if shock_from is not None and i >= shock_from:
            close = price * (1.25 if i % 3 else 0.8)
        out.append(
            _Bar(
                bar_start=start + timedelta(days=i),
                open=close * 0.998,
                close=close,
                volume=1000.0 + rng.random() * 500,
            )
        )
    return out


def test_events_and_sigma_at_each_session_do_not_depend_on_later_bars() -> None:
    past = build_history("AAA", _bars(260, seed=1))
    rewritten = build_history("AAA", _bars(260, seed=1, shock_from=200))
    for t in range(200):
        assert past.events[t] == rewritten.events[t], f"events changed at session {t}"
        for h in HORIZONS:
            assert past.sigma[h][t] == rewritten.sigma[h][t], f"sigma changed at {t}"


def test_session_dates_are_ist_trading_days() -> None:
    history = build_history("AAA", _bars(5))
    assert history.dates[0] == date(2025, 1, 1)
    assert history.index_of(date(2025, 1, 3)) == 2
    assert history.index_of(date(2030, 1, 1)) is None


def test_labelled_sessions_never_use_an_outcome_after_the_cutoff() -> None:
    history = build_history("AAA", _bars(260, seed=2))
    cutoff = history.dates[200]
    sessions = labelled_sessions({"AAA": history}, cutoff=cutoff)
    assert sessions, "expected labelled history before the cutoff"

    # Changing the bars after the cutoff must not change any label fitted at that cutoff.
    rewritten = build_history("AAA", _bars(260, seed=2, shock_from=201))
    assert labelled_sessions({"AAA": rewritten}, cutoff=cutoff) == sessions


def test_more_matured_history_adds_sessions_and_never_removes_them() -> None:
    history = build_history("AAA", _bars(260, seed=3))
    early = labelled_sessions({"AAA": history}, cutoff=history.dates[180])
    late = labelled_sessions({"AAA": history}, cutoff=history.dates[220])
    assert len(late) > len(early)
    # Sessions are grouped by horizon, so compare as multisets: nothing already fitted disappears.
    assert Counter(early) <= Counter(late)


def test_sessions_touched_by_a_price_jump_are_left_out_of_the_fit() -> None:
    bars = _bars(420, seed=4)
    halved = [
        _Bar(b.bar_start, b.open / 2, b.close / 2, b.volume) if i >= 200 else b
        for i, b in enumerate(bars)
    ]
    clean = build_history("AAA", bars)
    split = build_history("AAA", halved)
    cutoff = clean.dates[-1]
    for h in HORIZONS:
        kept = [s for s in labelled_sessions({"AAA": split}, cutoff) if s.horizon == h]
        full = [s for s in labelled_sessions({"AAA": clean}, cutoff) if s.horizon == h]
        # Dropped: the h sessions whose outcome straddles the step and MIN_HISTORY from it on.
        assert len(full) - len(kept) == h + MIN_HISTORY
    # Before the step is known, nothing is dropped.
    early = clean.dates[199]
    assert labelled_sessions({"AAA": split}, early) == labelled_sessions({"AAA": clean}, early)
