"""Selects and builds the live tick feed for the configured market-data provider (ADR-0012)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime

from stocksense_clock import Clock
from stocksense_config import MarketDataProvider, Settings
from stocksense_market_data import TickFeed
from stocksense_market_data.angelone import (
    AngelOneAuthError,
    AngelOneCredentials,
    AngelOneFeed,
    AngelOneSession,
    login,
)
from stocksense_observability import get_logger

from stocksense_tick_ingest.connection_manager import ConnectionManager

logger = get_logger(__name__)

LoginFn = Callable[[AngelOneCredentials, datetime], AngelOneSession]


async def build_feed(
    settings: Settings, clock: Clock, *, login_fn: LoginFn = login
) -> TickFeed | None:
    """The feed for `settings.market_data_provider`, or None when that provider's credentials are
    missing/rejected (the caller then runs in health-only mode)."""
    if settings.market_data_provider is MarketDataProvider.KITE:
        if not settings.kite_api_key or settings.kite_access_token is None:
            return None
        return ConnectionManager(
            settings.kite_api_key, settings.kite_access_token.get_secret_value()
        )

    credentials = AngelOneCredentials.from_settings(settings)
    if credentials is None:
        return None
    try:
        session = await asyncio.to_thread(login_fn, credentials, clock.now())
    except AngelOneAuthError as exc:
        logger.error("angelone_login_failed", extra={"reason": str(exc)})
        return None
    return AngelOneFeed(session)
