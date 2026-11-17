import asyncio
from unittest.mock import MagicMock, patch

from stocksense_security import generate_vault_key
from stocksense_tick_ingest.broker_auth import BrokerAuth, EncryptedTokenStore, check_token_health


def test_encrypted_token_store_round_trips() -> None:
    store = EncryptedTokenStore(generate_vault_key())
    encrypted = store.encrypt("my-access-token")
    assert store.decrypt(encrypted) == "my-access-token"
    assert b"my-access-token" not in encrypted


def test_login_url_delegates_to_kiteconnect() -> None:
    store = EncryptedTokenStore(generate_vault_key())
    with patch("stocksense_tick_ingest.broker_auth.KiteConnect") as mock_cls:
        mock_cls.return_value.login_url.return_value = "https://kite.trade/connect/login"
        auth = BrokerAuth("api-key", "api-secret", store)

        url = auth.login_url()

        assert url == "https://kite.trade/connect/login"
        mock_cls.assert_called_with(api_key="api-key")


def test_complete_login_exchanges_request_token_and_encrypts_result() -> None:
    store = EncryptedTokenStore(generate_vault_key())
    with patch("stocksense_tick_ingest.broker_auth.KiteConnect") as mock_cls:
        mock_cls.return_value.generate_session.return_value = {"access_token": "real-token"}
        auth = BrokerAuth("api-key", "api-secret", store)

        encrypted = auth.complete_login("some-request-token")

        mock_cls.return_value.generate_session.assert_called_once_with(
            "some-request-token", api_secret="api-secret"
        )
        assert store.decrypt(encrypted) == "real-token"


def test_client_sets_decrypted_access_token() -> None:
    store = EncryptedTokenStore(generate_vault_key())
    encrypted = store.encrypt("real-token")
    with patch("stocksense_tick_ingest.broker_auth.KiteConnect") as mock_cls:
        auth = BrokerAuth("api-key", "api-secret", store)

        auth.client(encrypted)

        mock_cls.return_value.set_access_token.assert_called_once_with("real-token")


def test_check_token_health_true_when_profile_call_succeeds() -> None:
    async def run() -> None:
        kite = MagicMock()
        kite.profile.return_value = {"user_id": "AB1234"}
        assert await check_token_health(kite) is True

    asyncio.run(run())


def test_check_token_health_false_on_any_exception() -> None:
    async def run() -> None:
        kite = MagicMock()
        kite.profile.side_effect = RuntimeError("token expired")
        assert await check_token_health(kite) is False

    asyncio.run(run())
