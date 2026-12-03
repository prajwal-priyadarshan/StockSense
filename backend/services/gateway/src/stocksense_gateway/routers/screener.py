"""GET /v1/screener - every symbol's belief at one horizon, plus the strongest re-rating and
de-rating beliefs, each with the reasons it ranks there (PHASE-04 §6.7).

The score is the belief's probability of re-rating minus its probability of de-rating; the shift
is how far the belief moved from the base rate. The re-rating and de-rating lists leave out no-edge
beliefs; `items` keeps every symbol, ordered by shift, so the dashboard is never empty.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from stocksense_schemas import ScreenerItem, ScreenerResponse

from stocksense_gateway.auth import tenant_of

router = APIRouter()
DEFAULT_LIMIT = 20


def _score(row: dict[str, Any]) -> float:
    """Re-rating minus de-rating probability: positive ranks as bullish, negative as bearish."""
    probs = row["probabilities"]
    return float(probs["rerate"] - probs["derate"])


def _shift(row: dict[str, Any]) -> float:
    prior = row.get("prior") or {}
    probs = row["probabilities"]
    return max((abs(probs[k] - prior[k]) for k in probs if k in prior), default=0.0)


def _item(row: dict[str, Any]) -> ScreenerItem:
    probs = row["probabilities"]
    reasons = list(row["no_edge_reasons"])
    reasons.extend(f"driven by {key} (weight {weight})" for key, weight in row["top_keys"])
    return ScreenerItem(
        symbol=row["symbol"],
        horizon=row["horizon"],
        score=round(_score(row), 6),
        probabilities=probs,
        no_edge=row["no_edge"],
        reasons=reasons,
        shift=round(_shift(row), 6),
    )


@router.get("/screener", response_model=ScreenerResponse)
async def get_screener(
    request: Request,
    horizon: int = Query(default=5, ge=1, le=20),
    limit: int = Query(default=DEFAULT_LIMIT, ge=1, le=200),
) -> ScreenerResponse:
    state = request.app.state.app_state
    rows = [r for r in await state.beliefs_repo.latest_beliefs() if r["horizon"] == horizon]
    actionable = [r for r in rows if not r["no_edge"]]
    # A name is only listed on the side it leans toward: re-rating lists score > 0, de-rating < 0.
    rerate = sorted(
        (r for r in actionable if _score(r) > 0), key=lambda r: (-_score(r), r["symbol"])
    )
    derate = sorted(
        (r for r in actionable if _score(r) < 0), key=lambda r: (_score(r), r["symbol"])
    )
    return ScreenerResponse(
        horizon=horizon,
        rerate=[_item(r) for r in rerate[:limit]],
        derate=[_item(r) for r in derate[:limit]],
        no_edge=len(rows) - len(actionable),
        items=[_item(r) for r in sorted(rows, key=lambda r: (-_shift(r), r["symbol"]))][:limit],
    )


LIST_NAMES = (
    "strongest_calibrated_setups",
    "belief_shift_15m",
    "regime_unusual_activity",
    "evidence_trend_conflict",
    "no_edge_universe",
)


@router.get("/screener/lists/{name}")
async def get_ranked_list(
    request: Request,
    name: str,
    horizon: int = Query(default=5, ge=1, le=20),
    scope: str = Query(default="universe", pattern="^(universe|watchlist)$"),
    limit: int = Query(default=DEFAULT_LIMIT, ge=1, le=200),
) -> dict[str, Any]:
    """One of the five ranked lists, each item with the reasons it ranks there. The lists are
    computed over the whole universe; `scope=watchlist` narrows one to the caller's own symbols,
    the only per-tenant step (E-46)."""
    if name not in LIST_NAMES:
        raise HTTPException(status_code=404, detail=f"no such list: {name}")
    state = request.app.state.app_state
    key = f"screener:{name}:{horizon}"
    ranked = await state.redis.zrange_with_scores(key, 0, -1, desc=True)
    if scope == "watchlist":
        ctx = tenant_of(request)
        wanted = set(await state.watchlist_repo.current(ctx, ctx.user_id, state.clock.now()))
        ranked = [(s, sc) for s, sc in ranked if s in wanted]
    ranked = ranked[:limit]
    raw = await state.redis.hmget(f"{key}:reasons", [s for s, _ in ranked]) if ranked else []
    items = []
    for (symbol, score), blob in zip(ranked, raw, strict=True):
        detail = json.loads(blob) if blob else {"reasons": []}
        items.append({"symbol": symbol, "score": score, "reasons": detail["reasons"]})
    return {"list": name, "horizon": horizon, "scope": scope, "items": items}
