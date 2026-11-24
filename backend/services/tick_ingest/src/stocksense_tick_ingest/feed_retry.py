"""Connect the broker feed at startup, and keep trying while the broker is unreachable.

A broker outage (or a network block) makes the login raise. Letting that end the process meant the
feed stayed down until someone restarted the service by hand, even after the broker was back. This
retries with a back-off instead. It is deliberately slow to start and capped: repeated logins in a
short time can themselves get an address blocked by the broker.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from stocksense_market_data import TickFeed

FEED_RETRY_INITIAL_SECONDS = 30.0
FEED_RETRY_FACTOR = 2.0
FEED_RETRY_MAX_SECONDS = 900.0  # 15 minutes


async def connect_with_retry(
    build: Callable[[], Awaitable[TickFeed | None]],
    *,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    initial: float = FEED_RETRY_INITIAL_SECONDS,
    factor: float = FEED_RETRY_FACTOR,
    maximum: float = FEED_RETRY_MAX_SECONDS,
    on_failure: Callable[[Exception, float], None] | None = None,
    wait_first: bool = False,
) -> TickFeed | None:
    """The feed from `build`, retrying after any error with a growing wait. `build` returning None
    means the credentials are missing or rejected, which retrying cannot fix: that is returned.
    `wait_first` is for a caller whose own first attempt has just failed: wait before trying."""
    delay = initial
    if wait_first:
        await sleep(delay)
        delay = min(delay * factor, maximum)
    while True:
        try:
            return await build()
        except Exception as exc:  # noqa: BLE001 - any login failure is retried; cancellation is not
            if on_failure is not None:
                on_failure(exc, delay)
            await sleep(delay)
            delay = min(delay * factor, maximum)
