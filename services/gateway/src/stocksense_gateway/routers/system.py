"""GET /v1/system/status (TRD §7.1)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from stocksense_schemas import SystemStatusResponse

router = APIRouter()


@router.get("/system/status", response_model=SystemStatusResponse)
async def get_system_status(request: Request) -> SystemStatusResponse:
    state = request.app.state.app_state
    feed_status = await state.redis.hgetall("status:feed")
    return SystemStatusResponse(
        feed_status=feed_status.get("status", "unknown"),
        market_session=state.clock.market_session().value,
        source_health={"redis": "ok"},
    )
