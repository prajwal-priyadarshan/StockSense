import asyncio
from datetime import UTC, datetime
from typing import Any

import pytest
from stocksense_config import Settings
from stocksense_tick_ingest.feed_status import (
    FEED_STATUS_KEY,
    report_feed_status,
    startup_feed_status,
    write_feed_status,
)

ANGEL_ENV = {
    "ANGEL_API_KEY": "key",
    "ANGEL_CLIENT_CODE": "A123456",
    "ANGEL_PIN": "4321",
    "ANGEL_TOTP_SECRET": "JBSWY3DPEHPK3PXP",
}


class FakeClock:
    def now(self) -> datetime:
        return datetime(2026, 10, 6, 9, 30, tzinfo=UTC)


class FakeWriter:
    def __init__(self) -> None:
        self.writes: list[tuple[str, dict[str, str]]] = []

    async def hset(self, key: str, mapping: dict[str, str]) -> None:
        self.writes.append((key, mapping))


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("MARKET_DATA_PROVIDER", "KITE_API_KEY", "KITE_ACCESS_TOKEN", *ANGEL_ENV):
        monkeypatch.delenv(name, raising=False)


def test_write_feed_status_sets_status_and_timestamp() -> None:
    writer = FakeWriter()

    asyncio.run(write_feed_status(writer, "connected", FakeClock()))  # type: ignore[arg-type]

    assert writer.writes == [
        (FEED_STATUS_KEY, {"status": "connected", "updated_at": "2026-10-06T09:30:00+00:00"})
    ]


def test_startup_status_is_down_without_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ANGEL_ENV:
        monkeypatch.delenv(name, raising=False)

    assert startup_feed_status(Settings(_env_file=None)) == "down"


def test_startup_status_is_auth_required_when_angel_credentials_are_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name, value in ANGEL_ENV.items():
        monkeypatch.setenv(name, value)

    assert startup_feed_status(Settings(_env_file=None)) == "auth_required"


def test_reporter_writes_current_status_each_interval_and_survives_errors() -> None:
    statuses: list[str] = ["connected", "degraded"]
    writes: list[str] = []

    class FlakyWriter:
        async def hset(self, key: str, mapping: dict[str, Any]) -> None:
            writes.append(mapping["status"])
            if len(writes) == 1:
                raise ConnectionError("redis blip")

    async def run() -> None:
        task = asyncio.create_task(
            report_feed_status(
                FlakyWriter(),  # type: ignore[arg-type]
                lambda: statuses.pop(0) if statuses else "down",
                FakeClock(),  # type: ignore[arg-type]
                interval=0,
            )
        )
        while len(writes) < 3:
            await asyncio.sleep(0)
        task.cancel()

    asyncio.run(run())

    assert writes == ["connected", "degraded", "down"]


def test_silent_connected_feed_is_degraded_during_the_session() -> None:
    from datetime import UTC, datetime, timedelta

    from stocksense_tick_ingest.feed_status import effective_feed_status

    now = datetime(2026, 11, 17, 5, 0, tzinfo=UTC)
    common = {"now": now, "in_session": True, "subscribed": True}
    fresh = now - timedelta(seconds=3)
    stale = now - timedelta(seconds=45)
    assert effective_feed_status("connected", last_tick_at=fresh, **common) == "connected"
    assert effective_feed_status("connected", last_tick_at=stale, **common) == "degraded"
    assert effective_feed_status("connected", last_tick_at=None, **common) == "degraded"


def test_silence_is_normal_outside_the_session_or_with_nothing_subscribed() -> None:
    from datetime import UTC, datetime, timedelta

    from stocksense_tick_ingest.feed_status import effective_feed_status

    now = datetime(2026, 11, 17, 5, 0, tzinfo=UTC)
    stale = now - timedelta(minutes=10)
    assert (
        effective_feed_status(
            "connected", last_tick_at=stale, now=now, in_session=False, subscribed=True
        )
        == "connected"
    )
    assert (
        effective_feed_status(
            "connected", last_tick_at=stale, now=now, in_session=True, subscribed=False
        )
        == "connected"
    )


def test_other_statuses_pass_through_untouched() -> None:
    from datetime import UTC, datetime

    from stocksense_tick_ingest.feed_status import effective_feed_status

    now = datetime(2026, 11, 17, 5, 0, tzinfo=UTC)
    for raw in ("down", "degraded", "auth_required"):
        assert (
            effective_feed_status(raw, last_tick_at=None, now=now, in_session=True, subscribed=True)
            == raw
        )
