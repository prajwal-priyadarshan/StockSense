"""GET /v1/system/status (TRD §7.1)."""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Request
from pydantic import ValidationError
from stocksense_data_access.belief_hot_copy import MARKET_REGIME_KEY
from stocksense_schemas import MarketRegimeModel, SystemStatusResponse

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


def market_regime(fields: dict[str, str]) -> MarketRegimeModel | None:
    """The stored regime, or None before the first live run or if the entry is unreadable."""
    try:
        return MarketRegimeModel.model_validate(fields) if fields else None
    except ValidationError:
        return None


@router.get("/system/status", response_model=SystemStatusResponse)
async def get_system_status(request: Request) -> SystemStatusResponse:
    state = request.app.state.app_state
    feed = await state.redis.hgetall("status:feed")
    regime = await state.redis.hgetall(MARKET_REGIME_KEY)
    return SystemStatusResponse(
        feed_status=effective_feed_status(feed, state.clock.now()),
        market_session=state.clock.market_session().value,
        source_health={"redis": "ok"},
        regime=market_regime(regime),
    )
