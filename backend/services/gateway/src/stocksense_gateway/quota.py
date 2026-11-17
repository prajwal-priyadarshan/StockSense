"""Spending a tenant's quota from a route (REMAINING-WORK A-44, F-41).

* `spend` counts one use of a rate quota (chat turns, deep analyses) and returns what is left, so
  the client can show it. Over the limit it answers 429 with the reset time.
* `ensure_room` checks a holding quota (watched symbols, alert rules) before a write.

A counter outage never blocks a request (the same rule as the rate limiter); the usage is simply
not counted. With no quota service configured (tests, tools) nothing is enforced.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException, Request
from stocksense_quotas import Dimension, QuotaExceeded, check_count, limit_for
from stocksense_tenancy import TenantContext

logger = logging.getLogger(__name__)


def _refuse(exc: QuotaExceeded) -> HTTPException:
    return HTTPException(
        status_code=429,
        detail=f"{exc.dimension.value.replace('_', ' ')} limit of {exc.limit} reached",
        headers={"X-Quota-Reset": exc.reset_at.isoformat()},
    )


async def spend(
    request: Request, ctx: TenantContext, dimension: Dimension
) -> dict[str, Any] | None:
    state = request.app.state.app_state
    quota = getattr(state, "quota", None)
    if quota is None:
        return None
    limit = limit_for(ctx, dimension)
    try:
        used = await quota.consume(ctx, dimension)
    except QuotaExceeded as exc:
        raise _refuse(exc) from exc
    except Exception:  # noqa: BLE001 - a counter outage must not take the feature down
        logger.warning("quota_store_unavailable", exc_info=True)
        return None
    return {"dimension": dimension.value, "limit": limit.limit, "remaining": limit.limit - used}


def ensure_room(request: Request, ctx: TenantContext, dimension: Dimension, count: int) -> None:
    state = request.app.state.app_state
    if getattr(state, "quota", None) is None:
        return
    try:
        check_count(ctx, dimension, count, state.clock.now())
    except QuotaExceeded as exc:
        raise _refuse(exc) from exc
