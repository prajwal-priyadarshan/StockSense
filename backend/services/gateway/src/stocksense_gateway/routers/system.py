"""GET /v1/system/status (TRD §7.1)."""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Request
from stocksense_schemas import SystemStatusResponse

router = APIRouter()

# The tick ingestor rewrites `status:feed` every 5 s (services/tick_ingest feed_status.py). Three
# missed beats means the writer is gone, so the feed cannot be confirmed up.
FEED_STALE_AFTER = timedelta(seconds=15)


def effective_feed_status(feed: dict[str, str], now: datetime) -> str:
    """The feed status as the gateway reports it: `unknown` if nothing usable was written, `down`
    if the last write is stale, otherwise the written status."""
    status = feed.get("status")
    updated_raw = feed.get("updated_at")
    if status is None or updated_raw is None:
        return "unknown"
    try:
        updated = datetime.fromisoformat(updated_raw)
    except ValueError:
        return "unknown"
    if updated.tzinfo is None:
        return "unknown"
    if now - updated > FEED_STALE_AFTER:
        return "down"
    return status


def trading_mode(state: object) -> str:
    """`live` only when the deployment is configured live; everything else is paper."""
    env = getattr(getattr(state, "settings", None), "stocksense_env", None)
    return "live" if getattr(env, "value", env) == "live" else "paper"


@router.get("/system/status", response_model=SystemStatusResponse)
async def get_system_status(request: Request) -> SystemStatusResponse:
    state = request.app.state.app_state
    feed = await state.redis.hgetall("status:feed")
    return SystemStatusResponse(
        feed_status=effective_feed_status(feed, state.clock.now()),
        market_session=state.clock.market_session().value,
        source_health={"redis": "ok"},
        trading_mode=trading_mode(state),
    )
