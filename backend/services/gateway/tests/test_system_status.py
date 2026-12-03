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
