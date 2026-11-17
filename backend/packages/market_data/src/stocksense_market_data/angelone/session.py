"""Angel One SmartAPI login (TOTP-based, no browser step).

Unlike Kite's redirect flow, Angel's official SDK logs in with client code + PIN + a TOTP code, so
a daily session can be created programmatically. The TOTP is derived from the injected `Clock`
time (never the system clock) so behaviour stays deterministic under replay/tests.

**Not yet exercised against a live Angel One account** — see `docs/research/angel-one.md`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from stocksense_config import Settings
from stocksense_security import totp_code

DEFAULT_API_ROOT = "https://apiconnect.angelone.in"
DEFAULT_WS_ROOT = "wss://smartapisocket.angelone.in/smart-stream"


class AngelOneAuthError(RuntimeError):
    """Login failed. Messages never include the PIN, TOTP secret, or any token."""


@dataclass(frozen=True)
class AngelOneCredentials:
    api_key: str
    client_code: str
    pin: str = field(repr=False)
    totp_secret: str = field(repr=False)
    api_root: str = DEFAULT_API_ROOT
    ws_root: str = DEFAULT_WS_ROOT

    @classmethod
    def from_settings(cls, settings: Settings) -> AngelOneCredentials | None:
        """None when any of the four required settings is missing (the service then runs in
        health-only mode instead of failing at startup)."""
        if not (
            settings.angel_api_key
            and settings.angel_client_code
            and settings.angel_pin
            and settings.angel_totp_secret
        ):
            return None
        return cls(
            api_key=settings.angel_api_key,
            client_code=settings.angel_client_code,
            pin=settings.angel_pin.get_secret_value(),
            totp_secret=settings.angel_totp_secret.get_secret_value(),
            api_root=settings.angel_api_root,
            ws_root=settings.angel_ws_root,
        )


@dataclass(frozen=True)
class AngelOneSession:
    smart: Any = field(repr=False)  # authenticated SmartApi.SmartConnect
    api_key: str
    client_code: str
    auth_token: str = field(repr=False)
    feed_token: str = field(repr=False)
    ws_root: str = DEFAULT_WS_ROOT


SmartConnectFactory = Callable[[str, str], Any]


def _default_smart_factory(api_key: str, root: str) -> Any:
    from SmartApi import SmartConnect

    return SmartConnect(api_key=api_key, root=root)


def login(
    credentials: AngelOneCredentials,
    now: datetime,
    *,
    smart_factory: SmartConnectFactory = _default_smart_factory,
) -> AngelOneSession:
    """Blocking; call via `asyncio.to_thread`. `now` (from the injected Clock) seeds the TOTP."""
    totp = totp_code(credentials.totp_secret, now)
    smart = smart_factory(credentials.api_key, credentials.api_root)
    try:
        response = smart.generateSession(credentials.client_code, credentials.pin, totp)
        if not response or not response.get("status"):
            detail = (response or {}).get("message") or "no response"
            raise AngelOneAuthError(f"Angel One login rejected: {detail}")
        data = response["data"]
        return AngelOneSession(
            smart=smart,
            api_key=credentials.api_key,
            client_code=credentials.client_code,
            auth_token=str(data["jwtToken"]),
            feed_token=str(data["feedToken"]),
            ws_root=credentials.ws_root,
        )
    except AngelOneAuthError:
        raise
    except (KeyError, TypeError) as exc:
        raise AngelOneAuthError("Angel One login response was missing expected fields") from exc
