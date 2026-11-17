from datetime import UTC, datetime, timedelta

from stocksense_tick_ingest.gap_detector import GapDetector

T0 = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


def test_no_gap_before_a_first_tick_is_recorded() -> None:
    detector = GapDetector(threshold=timedelta(seconds=30))
    assert detector.check(1, T0) is None


def test_no_gap_within_threshold() -> None:
    detector = GapDetector(threshold=timedelta(seconds=30))
    detector.record_tick(1, T0)
    assert detector.check(1, T0 + timedelta(seconds=10)) is None


def test_gap_detected_once_threshold_exceeded() -> None:
    detector = GapDetector(threshold=timedelta(seconds=30))
    detector.record_tick(1, T0)

    gap = detector.check(1, T0 + timedelta(seconds=31))

    assert gap is not None
    assert gap.instrument_token == 1
    assert gap.last_tick_at == T0
    assert gap.gap_seconds == 31.0


def test_gap_is_only_reported_once_until_a_fresh_tick_arrives() -> None:
    detector = GapDetector(threshold=timedelta(seconds=30))
    detector.record_tick(1, T0)

    first = detector.check(1, T0 + timedelta(seconds=31))
    second = detector.check(1, T0 + timedelta(seconds=40))

    assert first is not None
    assert second is None  # already reported; no fresh tick yet


def test_fresh_tick_clears_the_report_and_allows_a_new_gap() -> None:
    detector = GapDetector(threshold=timedelta(seconds=30))
    detector.record_tick(1, T0)
    detector.check(1, T0 + timedelta(seconds=31))

    detector.record_tick(1, T0 + timedelta(seconds=35))
    gap = detector.check(1, T0 + timedelta(seconds=70))

    assert gap is not None
    assert gap.last_tick_at == T0 + timedelta(seconds=35)


def test_instruments_are_tracked_independently() -> None:
    detector = GapDetector(threshold=timedelta(seconds=30))
    detector.record_tick(1, T0)
    detector.record_tick(2, T0 + timedelta(seconds=20))

    assert detector.check(1, T0 + timedelta(seconds=31)) is not None
    assert detector.check(2, T0 + timedelta(seconds=31)) is None
