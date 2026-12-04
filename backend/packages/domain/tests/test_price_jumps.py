from datetime import date, timedelta

from stocksense_domain import latest_price_jump, price_jump_steps

DAYS = [date(2026, 11, 1) + timedelta(days=i) for i in range(6)]


def test_a_halving_is_reported_with_the_day_it_happened() -> None:
    jump = latest_price_jump(DAYS, [1800.0, 1854.7, 1813.9, 950.5, 924.0, 906.0])
    assert jump is not None and jump.day == DAYS[3] and round(jump.change, 3) == -0.476
    assert "split or bonus" in jump.describe()


def test_ordinary_moves_and_old_jumps_are_not_reported() -> None:
    assert latest_price_jump(DAYS, [100.0, 112.0, 98.0, 99.0, 87.0, 90.0]) is None
    assert latest_price_jump(DAYS, [200.0, 100.0, 101.0, 102.0, 103.0, 104.0], lookback=3) is None
    assert latest_price_jump(DAYS[:1], [100.0]) is None


def test_every_step_is_listed() -> None:
    assert price_jump_steps([100.0, 50.0, 51.0, 100.0, 101.0]) == [1, 3]
    assert price_jump_steps([100.0]) == []
