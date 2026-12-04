"""GET /v1/system/status (TRD §7.1)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Request
from pydantic import ValidationError
from stocksense_clock import IST, load_holidays, sessions_between
from stocksense_data_access.belief_hot_copy import MARKET_REGIME_KEY
from stocksense_data_access.pipeline_runs_repo import PipelineRun
from stocksense_observability import get_logger
from stocksense_schemas import DataStatusModel, MarketRegimeModel, SystemStatusResponse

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


def data_status(
    latest: date | None, last_run: PipelineRun | None, today: date, holidays: frozenset[date]
) -> DataStatusModel:
    """Data is stale once a whole trading day before today is missing. Today itself never counts:
    its close arrives in the evening."""
    behind = 0 if latest is None else sessions_between(latest, today - timedelta(days=1), holidays)
    return DataStatusModel(
        latest_session=latest,
        sessions_behind=behind,
        stale=latest is None or behind > 0,
        last_run_date=last_run.run_date if last_run else None,
        last_run_finished_at=last_run.finished_at if last_run else None,
    )


async def _read_data_status(state: Any) -> DataStatusModel | None:
    """None when the database cannot be read: the status page must still answer."""
    now = state.clock.now()
    try:
        latest = await state.bars_repo.latest_session(now)
        last_run = await state.pipeline_runs.latest("cycle")
    except Exception:  # noqa: BLE001 - reported as unknown, never a 500
        get_logger(__name__).exception("data_status_unavailable")
        return None
    return data_status(latest, last_run, now.astimezone(IST).date(), load_holidays())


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
        data=await _read_data_status(state),
    )
