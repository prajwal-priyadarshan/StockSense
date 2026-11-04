from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from stocksense_price_scout._kite_dates import parse_kite_date

IST = ZoneInfo("Asia/Kolkata")


def test_naive_datetime_is_localized_to_ist() -> None:
    parsed = parse_kite_date(datetime(2026, 9, 23, 9, 15))
    assert parsed.tzinfo is not None
    assert parsed.utcoffset() == IST.utcoffset(datetime(2026, 9, 23))


def test_already_aware_datetime_is_passed_through_unchanged() -> None:
    aware = datetime(2026, 9, 23, 9, 15, tzinfo=UTC)
    assert parse_kite_date(aware) == aware


def test_iso_string_with_offset_is_parsed() -> None:
    parsed = parse_kite_date("2026-09-23T09:15:00+05:30")
    assert parsed.tzinfo is not None
    assert parsed.hour == 9


def test_iso_string_without_offset_is_localized_to_ist() -> None:
    parsed = parse_kite_date("2026-09-23T09:15:00")
    assert parsed.tzinfo is not None
    assert parsed.utcoffset() == IST.utcoffset(datetime(2026, 9, 23))
