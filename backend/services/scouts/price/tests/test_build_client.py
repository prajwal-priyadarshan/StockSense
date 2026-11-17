from datetime import UTC, datetime

import pytest
from stocksense_config import Settings
from stocksense_market_data.angelone import AngelOneClient
from stocksense_price_scout import main as scout_main

NOW = datetime(2026, 9, 24, 3, 45, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "MARKET_DATA_PROVIDER",
        "KITE_API_KEY",
        "KITE_ACCESS_TOKEN",
        "ANGEL_API_KEY",
        "ANGEL_CLIENT_CODE",
        "ANGEL_PIN",
        "ANGEL_TOTP_SECRET",
    ):
        monkeypatch.delenv(name, raising=False)


def test_angel_one_is_the_default_and_requires_its_credentials() -> None:
    with pytest.raises(SystemExit, match="ANGEL_API_KEY"):
        scout_main.build_client(Settings(_env_file=None), NOW)


def test_angel_one_client_uses_a_30_day_minute_window(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANGEL_API_KEY", "key")
    monkeypatch.setenv("ANGEL_CLIENT_CODE", "A123456")
    monkeypatch.setenv("ANGEL_PIN", "4321")
    monkeypatch.setenv("ANGEL_TOTP_SECRET", "JBSWY3DPEHPK3PXP")

    class FakeSession:
        smart = object()

    monkeypatch.setattr(scout_main, "login", lambda credentials, now: FakeSession())
    client, window_days = scout_main.build_client(Settings(_env_file=None), NOW)

    assert isinstance(client, AngelOneClient)
    assert window_days == 30


def test_kite_provider_requires_kite_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "kite")
    with pytest.raises(SystemExit, match="KITE_API_KEY"):
        scout_main.build_client(Settings(_env_file=None), NOW)


def test_kite_provider_uses_the_60_day_minute_window(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "kite")
    monkeypatch.setenv("KITE_API_KEY", "kite-key")
    monkeypatch.setenv("KITE_ACCESS_TOKEN", "kite-token")
    _, window_days = scout_main.build_client(Settings(_env_file=None), NOW)
    assert window_days == 60
