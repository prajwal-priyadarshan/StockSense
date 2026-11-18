"""An evidence event at session t never depends on any bar after t (REMAINING-WORK D-06; the module
docstring of `evidence.py` promises it). Changing every later bar must change nothing at t."""

from __future__ import annotations

import random

from hypothesis import given, settings
from hypothesis import strategies as st
from stocksense_belief.evidence import MIN_HISTORY, events_on_session


def _series(seed: int, n: int) -> tuple[list[float], list[float], list[float]]:
    rng = random.Random(seed)
    closes = [100.0]
    for _ in range(n - 1):
        closes.append(closes[-1] * (1 + rng.gauss(0.0005, 0.015)))
    opens = [c * (1 + rng.gauss(0, 0.004)) for c in closes]
    volumes = [1_000_000 * (1 + abs(rng.gauss(0, 0.6))) for _ in closes]
    return closes, opens, volumes


@given(seed=st.integers(0, 5_000), t_offset=st.integers(0, 60), junk_seed=st.integers(0, 5_000))
@settings(max_examples=60, deadline=None)
def test_events_at_t_ignore_everything_after_t(seed: int, t_offset: int, junk_seed: int) -> None:
    n = MIN_HISTORY + 90
    closes, opens, volumes = _series(seed, n)
    t = MIN_HISTORY + t_offset

    honest = events_on_session(closes[: t + 1], opens[: t + 1], volumes[: t + 1], t)

    # Replace every bar after t with unrelated, wild values.
    junk_c, junk_o, junk_v = _series(junk_seed + 99_999, n)
    closes2 = closes[: t + 1] + [c * 3.7 for c in junk_c[t + 1 :]]
    opens2 = opens[: t + 1] + [o * 0.2 for o in junk_o[t + 1 :]]
    volumes2 = volumes[: t + 1] + [v * 50 for v in junk_v[t + 1 :]]
    perturbed = events_on_session(closes2, opens2, volumes2, t)

    assert [(e.key, e.family) for e in honest] == [(e.key, e.family) for e in perturbed]


def test_nothing_fires_before_the_history_it_needs() -> None:
    closes, opens, volumes = _series(1, MIN_HISTORY + 5)
    assert events_on_session(closes, opens, volumes, MIN_HISTORY - 1) == []
