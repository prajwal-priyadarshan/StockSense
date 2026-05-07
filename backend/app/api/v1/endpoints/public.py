from fastapi import APIRouter

from app.api.v1.endpoints.recommendations import top_picks
from app.api.v1.endpoints.stocks import analyze_stock
from app.api.v1.endpoints.scores import list_scores, get_score

router = APIRouter()

# Convenience endpoints to match the spec examples:
# /api/v1/analyze/{stock}
# /api/v1/top-picks
# /api/v1/scores


@router.get("/analyze/{stock_symbol}")
async def analyze(stock_symbol: str):
    return await analyze_stock(stock_symbol)


@router.get("/top-picks")
async def top_picks_public():
    return await top_picks()


@router.get("/scores")
async def scores_public(limit: int = 50):
    return await list_scores(limit=limit)


@router.get("/scores/{stock_symbol}")
async def score_public(stock_symbol: str):
    return await get_score(stock_symbol)
