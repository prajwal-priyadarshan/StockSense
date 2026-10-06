"""GET /v1/screener - the symbols with the strongest re-rating and de-rating beliefs at one
horizon, each with the reasons it ranks there (PHASE-04 §6.7).

The score is the belief's probability of re-rating minus its probability of de-rating. A belief
that trips a no-edge condition stays in the list but is marked, and only counts toward `no_edge`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request
from stocksense_schemas import ScreenerItem, ScreenerResponse

router = APIRouter()
DEFAULT_LIMIT = 20


def _score(row: dict[str, Any]) -> float:
    """Re-rating minus de-rating probability: positive ranks as bullish, negative as bearish."""
    probs = row["probabilities"]
    return float(probs["rerate"] - probs["derate"])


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
    )
