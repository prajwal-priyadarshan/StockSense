"""Quota dimensions, plan limits, counters and enforcement.

A counter lives at `t:{tenant}:quota:{dimension}:{window}` where `{window}` is the integer index of
the time window, so a new window is a new key and old keys simply expire; nothing resets by hand.
Increment-and-read is one atomic store call, so concurrent requests cannot both squeeze under a
limit. If the counter store is lost, counters restart at zero (a safe default: nobody is wrongly
blocked) and `QuotaService` reports it through `on_store_reset`, so it is logged visibly (A-47).
"""

from __future__ import annotations

import functools
import inspect
import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from enum import StrEnum
from typing import Any, Protocol, TypeVar

from stocksense_tenancy import TenantContext, tenant_key

T = TypeVar("T")


class Dimension(StrEnum):
    API_REQUESTS = "api_requests"
    WS_CONNECTIONS = "ws_connections"
    SYMBOLS_WATCHED = "symbols_watched"
    CHAT_TURNS = "chat_turns"
    DEEP_ANALYSES = "deep_analyses"
    ALERT_RULES = "alert_rules"
    ALERTS = "alerts"
    TRADING_ORDERS = "trading_orders"


@dataclass(frozen=True)
class Limit:
    limit: int
    window_seconds: int


# Plan definitions are data, and the billing seam: a plan is a name and a table of limits.
PLANS: Mapping[str, Mapping[Dimension, Limit]] = {
    "free": {
        Dimension.API_REQUESTS: Limit(120, 60),
        Dimension.WS_CONNECTIONS: Limit(3, 1),
        Dimension.SYMBOLS_WATCHED: Limit(50, 1),
        Dimension.CHAT_TURNS: Limit(50, 86_400),
        Dimension.DEEP_ANALYSES: Limit(10, 86_400),
        Dimension.ALERT_RULES: Limit(25, 1),
        Dimension.ALERTS: Limit(20, 3_600),
        Dimension.TRADING_ORDERS: Limit(50, 86_400),
    },
    "pro": {
        Dimension.API_REQUESTS: Limit(600, 60),
        Dimension.WS_CONNECTIONS: Limit(10, 1),
        Dimension.SYMBOLS_WATCHED: Limit(500, 1),
        Dimension.CHAT_TURNS: Limit(500, 86_400),
        Dimension.DEEP_ANALYSES: Limit(100, 86_400),
        Dimension.ALERT_RULES: Limit(200, 1),
        Dimension.ALERTS: Limit(100, 3_600),
        Dimension.TRADING_ORDERS: Limit(500, 86_400),
    },
}


def limit_for(ctx: TenantContext, dimension: Dimension) -> Limit:
    """The plan's limit, with a per-tenant override from `ctx.quotas` (same window)."""
    base = PLANS.get(ctx.plan, PLANS["free"])[dimension]
    override = ctx.quotas.get(dimension.value)
    return Limit(override, base.window_seconds) if override is not None else base


IST = timezone(timedelta(hours=5, minutes=30))
USAGE_TTL_SECONDS = 3 * 86_400  # long enough for the daily rollup to run late and still see a day


def usage_key(ctx: TenantContext, dimension: Dimension, day: date) -> str:
    """`t:{tenant}:usage:{dimension}:{yyyymmdd}`: one counter per tenant, dimension and IST day,
    separate from the rate-limit window so a day's total survives the short window keys."""
    return tenant_key(ctx, "usage", dimension.value, day.strftime("%Y%m%d"))


def parse_usage_key(key: str) -> tuple[uuid.UUID, str, date] | None:
    """The inverse of `usage_key`, or None if `key` is not a usage key."""
    parts = key.split(":")
    if len(parts) != 5 or parts[0] != "t" or parts[2] != "usage":
        return None
    try:
        return uuid.UUID(parts[1]), parts[3], datetime.strptime(parts[4], "%Y%m%d").date()
    except ValueError:
        return None


class QuotaExceeded(Exception):
    """Carries what a client needs: which limit, what was seen, and when it resets."""

    def __init__(self, dimension: Dimension, limit: int, observed: int, reset_at: datetime) -> None:
        super().__init__(f"{dimension.value} quota exceeded ({observed}/{limit})")
        self.dimension = dimension
        self.limit = limit
        self.observed = observed
        self.reset_at = reset_at


class WindowCounter(Protocol):
    async def incr(self, key: str, ttl_seconds: int) -> int:
        """Atomically add one, set the expiry on first use, and return the new value."""
        ...


HEARTBEAT_KEY = "platform:quota:heartbeat"
HEARTBEAT_EVERY = timedelta(seconds=30)


class QuotaService:
    """Counts uses and refuses over-limit ones.

    A lost counter store (Redis flushed or restarted without its data) silently resets every
    counter to zero, which fails safe (nobody is wrongly blocked) but hides that limits stopped
    being enforced for a while (A-47). A heartbeat key is written with a long expiry; if the
    service has seen it before and it is gone, the store was reset, and `on_store_reset` is called
    once per reset with a message so it can be logged and alerted on.
    """

    def __init__(
        self,
        counter: WindowCounter,
        now: Callable[[], datetime],
        on_store_reset: Callable[[str], None] | None = None,
    ) -> None:
        self._counter = counter
        self._now = now
        self._on_store_reset = on_store_reset
        self._heartbeat_seen = False
        self._next_heartbeat: datetime | None = None

    async def _check_store_alive(self, now: datetime) -> None:
        """Notice a wiped counter store. Cheap: at most one call every HEARTBEAT_EVERY."""
        claim = getattr(self._counter, "set_if_absent", None)
        if claim is None or (self._next_heartbeat is not None and now < self._next_heartbeat):
            return
        self._next_heartbeat = now + HEARTBEAT_EVERY
        try:
            created = await claim(HEARTBEAT_KEY, now.isoformat(), 30 * 86_400)
        except Exception:  # noqa: BLE001 - the heartbeat must never break a request
            return
        if created and self._heartbeat_seen and self._on_store_reset is not None:
            self._on_store_reset("quota counters were reset: the counter store lost its data")
        if created or not self._heartbeat_seen:
            self._heartbeat_seen = True

    async def consume(self, ctx: TenantContext, dimension: Dimension, amount: int = 1) -> int:
        """Count `amount` against the tenant. Raises `QuotaExceeded` over the limit; the over-limit
        attempt is counted too, which is what a rate limiter wants."""
        limit = limit_for(ctx, dimension)
        now = self._now()
        await self._check_store_alive(now)
        window = int(now.timestamp()) // limit.window_seconds
        key = tenant_key(ctx, "quota", dimension.value, str(window))
        observed = 0
        for _ in range(amount):
            observed = await self._counter.incr(key, limit.window_seconds * 2)
        try:  # the daily total for billing and cost attribution; never allowed to break a request
            day = now.astimezone(IST).date()
            for _ in range(amount):
                await self._counter.incr(usage_key(ctx, dimension, day), USAGE_TTL_SECONDS)
        except Exception:  # noqa: BLE001
            pass
        if observed > limit.limit:
            reset = datetime.fromtimestamp((window + 1) * limit.window_seconds, tz=now.tzinfo)
            raise QuotaExceeded(dimension, limit.limit, observed, reset)
        return observed


def check_count(ctx: TenantContext, dimension: Dimension, count: int, now: datetime) -> None:
    """For a quota on how many things a tenant holds at once (watched symbols, alert rules), not
    how often it does something: refuse when `count` is over the limit. Nothing is counted in a
    window, so there is nothing to reset; `reset_at` is `now`: "as soon as you remove some"."""
    limit = limit_for(ctx, dimension)
    if count > limit.limit:
        raise QuotaExceeded(dimension, limit.limit, count, now)


def enforces_quota(
    dimension: Dimension, service_of: Callable[[Any], QuotaService] | None = None
) -> Callable[[Callable[..., Awaitable[T]]], Callable[..., Awaitable[T]]]:
    """Decorate an async function whose first argument is the `TenantContext` and which receives a
    `quota` keyword argument (or `self.quota`) holding the `QuotaService`. The check runs before
    the body, so a refused call does no work."""

    def decorate(fn: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
        if not inspect.iscoroutinefunction(fn):
            raise TypeError("@enforces_quota only wraps async functions")

        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> T:
            ctx = next((a for a in (*args, *kwargs.values()) if isinstance(a, TenantContext)), None)
            if ctx is None:
                raise TypeError("@enforces_quota needs a TenantContext argument")
            service = kwargs.get("quota")
            if service is None and service_of is not None:
                service = service_of(args[0])
            if not isinstance(service, QuotaService):
                raise TypeError("@enforces_quota needs a QuotaService")
            await service.consume(ctx, dimension)
            return await fn(*args, **kwargs)

        return wrapper

    return decorate
