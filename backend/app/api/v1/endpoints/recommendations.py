from fastapi import APIRouter
from app.services.stock_service import get_top_picks

router = APIRouter()

@router.get("/top-picks")
async def top_picks():
    top_stocks = await get_top_picks()
    return top_stocks
