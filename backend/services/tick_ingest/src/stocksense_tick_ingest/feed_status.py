"""Publishes broker feed health to the `status:feed` hash (PHASE-02 §6.1.2, §6.4.5). The gateway's
`/v1/system/status` reads `status` from it; `updated_at` lets a reader tell a live reporter from a
stale one."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Protocol

from stocksense_clock import Clock
from stocksense_config import MarketDataProvider, Settings
from stocksense_market_data.angelone import AngelOneCredentials
from stocksense_observability import get_logger

logger = get_logger(__name__)

FEED_STATUS_KEY = "status:feed"
REPORT_INTERVAL_SECONDS = 5.0


class FeedHashWriter(Protocol):
    """The part of `RedisClient` this module uses (kept narrow so tests need no Redis)."""

    async def hset(self, key: str, mapping: dict[str, str]) -> None: ...


async def write_feed_status(writer: FeedHashWriter, status: str, clock: Clock) -> None:
    await writer.hset(FEED_STATUS_KEY, {"status": status, "updated_at": clock.now().isoformat()})


def startup_feed_status(settings: Settings) -> str:
    """Status to report when no feed could be built. `auth_required` when credentials are
    configured (so the only way to get here is a rejected login); `down` when they are missing."""
    if settings.market_data_provider is MarketDataProvider.KITE:
        configured = bool(settings.kite_api_key and settings.kite_access_token)
    else:
        configured = AngelOneCredentials.from_settings(settings) is not None
    return "auth_required" if configured else "down"


async def report_feed_status(
    writer: FeedHashWriter,
    get_status: Callable[[], str],
    clock: Clock,
    interval: float = REPORT_INTERVAL_SECONDS,
) -> None:
    while True:
        try:
            await write_feed_status(writer, get_status(), clock)
        except Exception:  # noqa: BLE001 - keep reporting; a Redis blip must not kill the loop
            logger.exception("feed_status_write_failed")
        await asyncio.sleep(interval)
