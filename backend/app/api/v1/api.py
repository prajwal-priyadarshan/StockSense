from fastapi import APIRouter

from app.api.v1.endpoints import stocks, recommendations, scores, public, news, demo

api_router = APIRouter()
api_router.include_router(stocks.router, prefix="/stocks", tags=["stocks"])
api_router.include_router(recommendations.router, prefix="/recommendations", tags=["recommendations"])
api_router.include_router(scores.router, prefix="/scores", tags=["scores"])
api_router.include_router(public.router, tags=["public"])
api_router.include_router(news.router, prefix="/news", tags=["news"])
api_router.include_router(demo.router, tags=["demo"])
