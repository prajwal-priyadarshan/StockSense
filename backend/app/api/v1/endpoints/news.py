from fastapi import APIRouter

from app.services.news_collector import collect_news_from_feeds, get_recent_news

router = APIRouter()


@router.get("/", summary="Get recent collected news")
async def list_news(limit: int = 20):
    return await get_recent_news(limit=limit)


@router.post("/collect", summary="Collect news from RSS feeds")
async def collect_news():
    items = await collect_news_from_feeds()
    return {"collected": len(items), "items": items}
