import math

from stocksense_belief.evidence import MIN_HISTORY, events_on_session


def _flat(n: int, price: float = 100.0) -> tuple[list[float], list[float], list[float]]:
    closes = [price] * n
    opens = [price] * n
    volumes = [1000.0] * n
    return closes, opens, volumes


def test_no_events_before_enough_history_for_the_regime_baseline() -> None:
    closes, opens, volumes = _flat(MIN_HISTORY)
    closes[-1] = 150.0
    assert events_on_session(closes, opens, volumes, MIN_HISTORY - 1) == []


def test_a_breakout_fires_once_on_the_first_session_of_the_new_high() -> None:
    closes, opens, volumes = _flat(MIN_HISTORY + 5)
    t = MIN_HISTORY + 1
    closes[t] = 110.0  # 10% above the 20-session high: strong
    opens[t] = closes[t - 1]  # no gap, so only the breakout fires
    keys = [e.key for e in events_on_session(closes, opens, volumes, t)]
    assert "technical.breakout_20d:strong" in keys
    # The next session stays above the old high. That is the same state, so nothing fires.
    closes[t + 1] = 111.0
    opens[t + 1] = closes[t]
    later = [e.evidence_type for e in events_on_session(closes, opens, volumes, t + 1)]
    assert "technical.breakout_20d" not in later


def test_volume_spike_strength_follows_the_multiple_of_average_volume() -> None:
    closes, opens, volumes = _flat(MIN_HISTORY + 1)
    t = MIN_HISTORY
    volumes[t] = 2500.0  # 2.5x average
    strong = {e.key for e in events_on_session(closes, opens, volumes, t)}
    assert "technical.volume_spike:strong" in strong
    volumes[t] = 1600.0  # 1.6x average
    weak = {e.key for e in events_on_session(closes, opens, volumes, t)}
    assert "technical.volume_spike:weak" in weak


def test_opening_gap_is_measured_against_the_previous_close() -> None:
    closes, opens, volumes = _flat(MIN_HISTORY + 1)
    t = MIN_HISTORY
    opens[t] = 103.0  # +3% gap, strong
    keys = {e.key for e in events_on_session(closes, opens, volumes, t)}
    assert "technical.gap_up:strong" in keys


def test_moving_average_cross_up_happens_once_for_a_dip_then_rise() -> None:
    flat, down, up = 130, 30, 60
    closes = [100.0] * flat
    closes += [100.0 - 0.5 * i for i in range(1, down + 1)]
    bottom = closes[-1]
    closes += [bottom + 0.5 * i for i in range(1, up + 1)]
    opens = list(closes)
    volumes = [1000.0] * len(closes)
    crosses = []
    for t in range(MIN_HISTORY, len(closes)):
        for e in events_on_session(closes, opens, volumes, t):
            if e.evidence_type.startswith("technical.cross"):
                crosses.append((t, e.evidence_type))
    assert [name for _, name in crosses] == ["technical.cross_up"]


def test_volatility_regime_fires_on_entering_high_volatility_not_while_staying() -> None:
    calm = [100.0]
    for i in range(160):
        calm.append(calm[-1] * (1.001 if i % 2 == 0 else 0.999))
    wild = list(calm)
    for i in range(40):
        wild.append(wild[-1] * (1.05 if i % 2 == 0 else 0.95))
    opens = list(wild)
    volumes = [1000.0] * len(wild)
    fired = []
    for t in range(MIN_HISTORY, len(wild)):
        for e in events_on_session(wild, opens, volumes, t):
            if e.evidence_type == "quant.vol_regime_high":
                fired.append(t)
    assert fired, "expected the entry into high volatility to be detected"
    assert all(t > 160 for t in fired)
    assert fired == [fired[0]]  # one event on entry; a strength change is not a new event


def test_every_event_reports_a_source_and_half_life() -> None:
    closes, opens, volumes = _flat(MIN_HISTORY + 1)
    opens[MIN_HISTORY] = 103.0
    for event in events_on_session(closes, opens, volumes, MIN_HISTORY):
        assert event.source in {"technical", "quant"}
        assert math.isfinite(event.half_life_sessions) and event.half_life_sessions > 0
