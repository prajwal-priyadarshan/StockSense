from datetime import date

from stocksense_quant import add_trading_days, is_trading_day

# 2 Oct 2026 (Gandhi Jayanti) is an NSE holiday in the test set.
HOLIDAYS = frozenset({date(2026, 10, 2)})


def test_weekends_are_not_trading_days() -> None:
    assert not is_trading_day(date(2026, 10, 3), HOLIDAYS)  # Saturday
    assert is_trading_day(date(2026, 10, 5), HOLIDAYS)  # Monday


def test_horizon_skips_weekend_and_holiday() -> None:
    # Thursday 1 Oct + 1 trading day: Friday 2 Oct is a holiday, so Monday 5 Oct.
    assert add_trading_days(date(2026, 10, 1), 1, HOLIDAYS) == date(2026, 10, 5)


def test_horizon_from_saturday_skips_to_monday() -> None:
    assert add_trading_days(date(2026, 10, 3), 1, HOLIDAYS) == date(2026, 10, 5)


def test_zero_days_is_identity() -> None:
    assert add_trading_days(date(2026, 10, 1), 0, HOLIDAYS) == date(2026, 10, 1)


def test_five_trading_days_spans_one_week() -> None:
    # Monday 5 Oct + 5 trading days = Monday 12 Oct.
    assert add_trading_days(date(2026, 10, 5), 5, HOLIDAYS) == date(2026, 10, 12)
