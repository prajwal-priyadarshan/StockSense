"""Broker login flow and encrypted access-token storage (PHASE-02 §6.1).

Kite Connect access tokens are short-lived — they force-expire daily, roughly 06:45–07:30 IST,
per `docs/research/broker.md` (V3) — and there is no refresh-token flow, so a human must complete
the login redirect once per trading day. This wraps that token exchange and never logs the token
or API secret (PHASE-02 §6.1.3).

**Unverified against a live Kite account** in this build (no credentials available). The exchange
matches Kite Connect's documented REST flow (kite.trade/docs/connect/v3/user/) but has never
actually been run.
"""

from __future__ import annotations

import asyncio

from cryptography.fernet import Fernet
from kiteconnect import KiteConnect


class EncryptedTokenStore:
    """Encrypts/decrypts the access token at rest with a Fernet key (symmetric, authenticated)."""

    def __init__(self, key: bytes) -> None:
        self._fernet = Fernet(key)

    def encrypt(self, access_token: str) -> bytes:
        return self._fernet.encrypt(access_token.encode("utf-8"))

    def decrypt(self, encrypted: bytes) -> str:
        return self._fernet.decrypt(encrypted).decode("utf-8")


class BrokerAuth:
    def __init__(self, api_key: str, api_secret: str, token_store: EncryptedTokenStore) -> None:
        self._api_key = api_key
        self._api_secret = api_secret
        self._token_store = token_store

    def login_url(self) -> str:
        return str(KiteConnect(api_key=self._api_key).login_url())

    def complete_login(self, request_token: str) -> bytes:
        """Exchange `request_token` (from the login redirect) for an access token; returns it
        encrypted, ready to persist."""
        kite = KiteConnect(api_key=self._api_key)
        session = kite.generate_session(request_token, api_secret=self._api_secret)
        access_token: str = str(session["access_token"])
        return self._token_store.encrypt(access_token)

    def client(self, encrypted_access_token: bytes) -> KiteConnect:
        """A `KiteConnect` REST client authenticated with the decrypted access token."""
        kite = KiteConnect(api_key=self._api_key)
        kite.set_access_token(self._token_store.decrypt(encrypted_access_token))
        return kite


async def check_token_health(kite: KiteConnect) -> bool:
    """True if the access token is still valid. Any failure (expired token, network error) means
    "not confirmed healthy" — the caller should raise `status:feed=auth_required` either way and
    let a human re-run the login flow."""
    try:
        await asyncio.to_thread(kite.profile)
    except Exception:  # noqa: BLE001 - any failure means "treat as unhealthy", not just auth errors
        return False
    return True
