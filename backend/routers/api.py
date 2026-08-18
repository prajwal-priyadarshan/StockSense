from __future__ import annotations

from fastapi import APIRouter

from routers import demo, news, pipeline, recommendations, scores, stocks

api_router = APIRouter()
api_router.include_router(stocks.router, prefix="/stocks", tags=["stocks"])
api_router.include_router(recommendations.router, prefix="/recommendations", tags=["recommendations"])
api_router.include_router(scores.router, prefix="/scores", tags=["scores"])
api_router.include_router(news.router, prefix="/news", tags=["news"])
api_router.include_router(pipeline.router, prefix="/pipeline", tags=["pipeline"])
api_router.include_router(demo.router, tags=["demo"])
