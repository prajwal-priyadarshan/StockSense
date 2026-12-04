from datetime import UTC, datetime, timedelta

from stocksense_gateway.routers.system import FEED_STALE_AFTER, effective_feed_status

NOW = datetime(2026, 10, 6, 10, 0, tzinfo=UTC)


def _feed(status: str = "connected", age: timedelta = timedelta(seconds=2)) -> dict[str, str]:
    return {"status": status, "updated_at": (NOW - age).isoformat()}


def test_fresh_status_is_reported_as_written() -> None:
    assert effective_feed_status(_feed("degraded"), NOW) == "degraded"


def test_stale_status_is_reported_as_down() -> None:
    assert (
        effective_feed_status(_feed("connected", FEED_STALE_AFTER + timedelta(seconds=1)), NOW)
        == "down"
    )


def test_status_exactly_at_the_threshold_is_still_fresh() -> None:
    assert effective_feed_status(_feed("connected", FEED_STALE_AFTER), NOW) == "connected"


def test_missing_hash_is_unknown() -> None:
    assert effective_feed_status({}, NOW) == "unknown"


def test_missing_timestamp_is_unknown() -> None:
    assert effective_feed_status({"status": "connected"}, NOW) == "unknown"


def test_unparseable_or_naive_timestamp_is_unknown() -> None:
    assert (
        effective_feed_status({"status": "connected", "updated_at": "yesterday"}, NOW) == "unknown"
    )
    naive = {"status": "connected", "updated_at": "2026-10-06T09:59:58"}
    assert effective_feed_status(naive, NOW) == "unknown"


def test_the_regime_is_read_when_stored_and_absent_otherwise() -> None:
    from stocksense_gateway.routers.system import market_regime

    stored = {"label": "calm", "probability": "0.9100", "as_of": "2026-12-03",
              "annualised_vol": "0.1200"}  # fmt: skip
    regime = market_regime(stored)
    assert regime is not None and regime.label == "calm" and regime.probability == 0.91
    assert market_regime({}) is None
    assert market_regime({"label": "calm"}) is None  # half-written entry: never guess


def test_data_is_stale_once_a_whole_trading_day_is_missing() -> None:
    from datetime import date

    from stocksense_gateway.routers.system import data_status

    holidays = frozenset({date(2026, 11, 24)})
    friday = date(2026, 12, 4)
    # Yesterday's close is there; today's has not happened yet.
    fresh = data_status(date(2026, 12, 3), None, friday, holidays)
    assert (fresh.sessions_behind, fresh.stale) == (0, False)
    old = data_status(date(2026, 12, 1), None, friday, holidays)
    assert (old.sessions_behind, old.stale) == (2, True)
    # Over a weekend and a holiday nothing is missing.
    assert not data_status(date(2026, 11, 20), None, date(2026, 11, 23), holidays).stale
    assert not data_status(date(2026, 11, 23), None, date(2026, 11, 25), holidays).stale
    none = data_status(None, None, friday, holidays)
    assert none.latest_session is None and none.stale


def test_the_last_completed_run_is_reported() -> None:
    from datetime import date

    from stocksense_data_access.pipeline_runs_repo import PipelineRun
    from stocksense_gateway.routers.system import data_status

    run = PipelineRun(date(2026, 12, 3), "cycle", "ok", {}, None, NOW, NOW)
    status = data_status(date(2026, 12, 3), run, date(2026, 12, 4), frozenset())
    assert status.last_run_date == date(2026, 12, 3) and status.last_run_finished_at == NOW
