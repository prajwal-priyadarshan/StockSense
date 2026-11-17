import asyncio
from datetime import UTC, datetime

import pytest
from stocksense_clock import LiveClock
from stocksense_config import Settings
from stocksense_market_data.angelone import AngelOneAuthError, AngelOneFeed, AngelOneSession
from stocksense_tick_ingest.connection_manager import ConnectionManager
from stocksense_tick_ingest.feed_factory import build_feed

ANGEL_ENV = {
    "ANGEL_API_KEY": "key",
    "ANGEL_CLIENT_CODE": "A123456",
    "ANGEL_PIN": "4321",
    "ANGEL_TOTP_SECRET": "JBSWY3DPEHPK3PXP",
}


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "MARKET_DATA_PROVIDER",
        "KITE_API_KEY",
        "KITE_ACCESS_TOKEN",
        *ANGEL_ENV,
    ):
        monkeypatch.delenv(name, raising=False)


def _build(**kwargs):  # noqa: ANN003, ANN202
    return asyncio.run(build_feed(Settings(_env_file=None), LiveClock(), **kwargs))


def test_defaults_to_angel_one_and_health_only_without_credentials() -> None:
    assert _build() is None


def test_angel_one_login_receives_clock_time_and_returns_feed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name, value in ANGEL_ENV.items():
        monkeypatch.setenv(name, value)
    seen: list[datetime] = []

    def fake_login(credentials, now):  # noqa: ANN001, ANN202
        seen.append(now)
        assert credentials.client_code == "A123456"
        return AngelOneSession(
            smart=object(), api_key="key", client_code="A123456", auth_token="t", feed_token="f"
        )

    feed = _build(login_fn=fake_login)

    assert isinstance(feed, AngelOneFeed)
    assert len(seen) == 1
    assert seen[0].tzinfo is UTC or seen[0].utcoffset() is not None


def test_rejected_angel_one_login_falls_back_to_health_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name, value in ANGEL_ENV.items():
        monkeypatch.setenv(name, value)

    def rejecting_login(credentials, now):  # noqa: ANN001, ANN202
        raise AngelOneAuthError("Angel One login rejected: Invalid TOTP")

    assert _build(login_fn=rejecting_login) is None


def test_kite_provider_needs_its_own_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "kite")
    assert _build() is None  # Angel credentials are irrelevant for the Kite provider

    monkeypatch.setenv("KITE_API_KEY", "kite-key")
    monkeypatch.setenv("KITE_ACCESS_TOKEN", "kite-token")
    assert isinstance(_build(), ConnectionManager)
