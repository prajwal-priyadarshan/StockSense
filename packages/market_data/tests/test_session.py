from datetime import UTC, datetime
from typing import Any

import pyotp
import pytest
from stocksense_config import Settings
from stocksense_market_data.angelone import AngelOneAuthError, AngelOneCredentials, login

TOTP_SECRET = "JBSWY3DPEHPK3PXP"
NOW = datetime(2026, 9, 24, 3, 45, tzinfo=UTC)


class FakeSmart:
    def __init__(self, response: Any) -> None:
        self.response = response
        self.calls: list[tuple[str, str, str]] = []

    def generateSession(self, client_code: str, pin: str, totp: str) -> Any:  # noqa: N802
        self.calls.append((client_code, pin, totp))
        return self.response


def _credentials() -> AngelOneCredentials:
    return AngelOneCredentials("key", "A123456", pin="4321", totp_secret=TOTP_SECRET)


def test_login_derives_totp_from_injected_time_and_returns_tokens() -> None:
    smart = FakeSmart(
        {
            "status": True,
            "data": {"jwtToken": "Bearer jwt", "feedToken": "feed", "refreshToken": "r"},
        }
    )
    session = login(_credentials(), NOW, smart_factory=lambda api_key: smart)

    assert smart.calls == [("A123456", "4321", pyotp.TOTP(TOTP_SECRET).at(NOW))]
    assert session.auth_token == "Bearer jwt"
    assert session.feed_token == "feed"
    assert session.smart is smart
    assert session.client_code == "A123456"


def test_login_rejection_raises_without_leaking_secrets() -> None:
    smart = FakeSmart({"status": False, "message": "Invalid TOTP", "errorcode": "AB1050"})
    with pytest.raises(AngelOneAuthError, match="Invalid TOTP") as exc_info:
        login(_credentials(), NOW, smart_factory=lambda api_key: smart)
    assert "4321" not in str(exc_info.value)
    assert TOTP_SECRET not in str(exc_info.value)


@pytest.mark.parametrize("response", [None, {}, {"status": True, "data": {"jwtToken": "x"}}])
def test_login_malformed_response_is_an_auth_error(response: Any) -> None:
    with pytest.raises(AngelOneAuthError):
        login(_credentials(), NOW, smart_factory=lambda api_key: FakeSmart(response))


def test_credentials_and_session_repr_hide_secrets() -> None:
    assert "4321" not in repr(_credentials())
    assert TOTP_SECRET not in repr(_credentials())
    smart = FakeSmart(
        {"status": True, "data": {"jwtToken": "SECRETJWT", "feedToken": "SECRETFEED"}}
    )
    session = login(_credentials(), NOW, smart_factory=lambda api_key: smart)
    assert "SECRETJWT" not in repr(session)
    assert "SECRETFEED" not in repr(session)


def test_credentials_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("ANGEL_API_KEY", "ANGEL_CLIENT_CODE", "ANGEL_PIN", "ANGEL_TOTP_SECRET"):
        monkeypatch.delenv(name, raising=False)
    assert AngelOneCredentials.from_settings(Settings(_env_file=None)) is None

    monkeypatch.setenv("ANGEL_API_KEY", "key")
    monkeypatch.setenv("ANGEL_CLIENT_CODE", "A123456")
    monkeypatch.setenv("ANGEL_PIN", "4321")
    assert AngelOneCredentials.from_settings(Settings(_env_file=None)) is None  # TOTP still missing

    monkeypatch.setenv("ANGEL_TOTP_SECRET", TOTP_SECRET)
    credentials = AngelOneCredentials.from_settings(Settings(_env_file=None))
    assert credentials == _credentials()
