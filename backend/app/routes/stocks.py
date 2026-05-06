from fastapi import APIRouter, Depends
from app.services.analysis import get_stock_analysis, get_top_picks
from app.models.stock import StockAnalysis

router = APIRouter()

@router.get("/analyze/{stock_symbol}", response_model=StockAnalysis)
async def analyze_stock(stock_symbol: str):
    """
    Analyzes a given stock symbol and returns AI-generated scores.
    """
    analysis = await get_stock_analysis(stock_symbol)
    return analysis

@router.get("/top-picks")
async def top_picks():
    """
    Returns a list of top recommended stocks based on AI scores.
    """
    picks = await get_top_picks()
    return {"top_picks": picks}
