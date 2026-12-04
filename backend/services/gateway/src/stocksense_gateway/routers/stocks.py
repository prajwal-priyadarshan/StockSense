"""GET /v1/stocks/{symbol} - quote, bars, open forecasts and beliefs (TRD §7.1). The quote falls
back to the latest daily close when there is no live price, so a stock is viewable after hours.
"""

from __future__ import annotations

import math
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Query, Request
from stocksense_belief.labels import describe_challenge, describe_key
from stocksense_clock import IST
from stocksense_domain import Symbol
from stocksense_schemas import (
    BarModel,
    BeliefModel,
    DailyCloseModel,
    EvidenceModel,
    ForecastModel,
    StockPageResponse,
)

from stocksense_gateway.quotes import build_quote

router = APIRouter()
CHART_CALENDAR_DAYS = 180  # about six months of daily closes


@router.get("/stocks/{symbol}", response_model=StockPageResponse)
async def get_stock_page(symbol: str, request: Request) -> StockPageResponse:
    state = request.app.state.app_state
    normalised = symbol.upper()

    now = state.clock.now()
    quote = await build_quote(state, normalised, now)
    if quote is None:
        raise HTTPException(status_code=404, detail=f"no price for {normalised}")

    bars = await state.bars_repo.read_bars("1m", Symbol(normalised), now - timedelta(hours=1), now)
    daily = await state.bars_repo.read_bars(
        "1d", Symbol(normalised), now - timedelta(days=CHART_CALENDAR_DAYS), now
    )
    open_forecasts = await state.forecasts_repo.latest_for_symbol(normalised)
    beliefs = await state.beliefs_repo.latest_beliefs(normalised)

    return StockPageResponse(
        symbol=normalised,
        quote=quote,
        bars_1m=[
            BarModel(
                bar_start=bar.bar_start,
                bar_end=bar.bar_end,
                open=bar.open,
                high=bar.high,
                low=bar.low,
                close=bar.close,
                volume=bar.volume,
                vwap=bar.vwap,
                is_final=bar.is_final,
            )
            for bar in bars
        ],
        daily_closes=[
            DailyCloseModel(day=bar.bar_start.astimezone(IST).date(), close=bar.close)
            for bar in daily
        ],
        forecasts=[
            ForecastModel(
                forecast_id=f.forecast_id,
                model=f.model,
                horizon=f.horizon,
                issue_date=f.issue_date,
                maturity_date=f.maturity_date,
                issue_close=f.issue_close,
                price_quantiles={
                    level: round(f.issue_close * math.exp(log_return), 2)
                    for level, log_return in f.quantiles.items()
                },
                scenario_probs=f.scenario_probs,
            )
            for f in open_forecasts
        ],
        beliefs=[
            BeliefModel(
                horizon=b["horizon"],
                issue_date=b["issue_date"],
                probabilities=b["probabilities"],
                total_weight=b["total_weight"],
                no_edge=b["no_edge"],
                no_edge_reasons=b["no_edge_reasons"],
                top_evidence=[(key, weight) for key, weight in b["top_keys"]],
                challenges=[describe_challenge(c["check"], c["action"]) for c in b["challenges"]],
            )
            for b in beliefs
        ],
    )


@router.get("/stocks/{symbol}/evidence", response_model=list[EvidenceModel])
async def get_stock_evidence(symbol: str, request: Request, days: int = 30) -> list[EvidenceModel]:
    state = request.app.state.app_state
    since = (state.clock.now().astimezone(IST).date()) - timedelta(days=days)
    rows = await state.beliefs_repo.recent_evidence(symbol.upper(), since)
    lookup = getattr(state.beliefs_repo, "lr_observations", None)
    observed = await lookup(sorted({r.evidence_key for r in rows}), 5) if lookup else {}
    return [
        EvidenceModel(
            evidence_key=row.evidence_key,
            label=describe_key(row.evidence_key),
            source=row.source,
            cluster_id=row.cluster_id,
            valid_date=row.valid_date,
            half_life_sessions=row.half_life_sessions,
            known_time=row.known_time,
            n_obs=observed.get(row.evidence_key),
        )
        for row in rows
    ]


@router.get("/evidence/{evidence_id}")
async def get_evidence(evidence_id: str, request: Request) -> dict[str, object]:
    """One piece of evidence with everything the ledger holds about it. Evidence is class S, so
    any signed-in caller may read it; an unknown id is a 404."""
    row = await request.app.state.app_state.beliefs_repo.evidence_by_id(evidence_id)
    if row is None:
        raise HTTPException(status_code=404, detail="no such evidence")
    return {
        "evidence_id": row.evidence_id,
        "symbol": row.symbol,
        "evidence_key": row.evidence_key,
        "evidence_type": row.evidence_type,
        "strength": row.strength,
        "source": row.source,
        "cluster_id": row.cluster_id,
        "valid_date": row.valid_date.isoformat(),
        "known_time": row.known_time.isoformat(),
        "half_life_sessions": row.half_life_sessions,
    }


@router.get("/stocks/{symbol}/forecasts")
async def get_stock_forecasts(
    symbol: str,
    request: Request,
    horizon: int | None = Query(default=None, ge=1, le=20),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[dict[str, object]]:
    """Forecast history for a symbol: what was issued, and for matured ones what happened."""
    rows = await request.app.state.app_state.forecasts_repo.history_for_symbol(
        symbol.upper(), limit, horizon
    )
    return [
        {
            **r,
            "issue_date": r["issue_date"].isoformat(),
            "maturity_date": r["maturity_date"].isoformat(),
        }
        for r in rows
    ]
