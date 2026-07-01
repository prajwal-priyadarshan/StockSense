from fastapi import APIRouter, HTTPException, Query
from app.services.stock_service import get_stock_data, get_all_stocks, get_historical_prices
from app.services.ai_analyzer import get_ai_score

router = APIRouter()

@router.get("/")
async def read_stocks():
    stocks = await get_all_stocks()
    return stocks

@router.get("/analyze/{stock_symbol}")
async def analyze_stock(stock_symbol: str):
    stock_data = await get_stock_data(stock_symbol)
    if not stock_data:
        raise HTTPException(status_code=404, detail="Stock not found")
    
    ai_score = await get_ai_score(stock_symbol)
    
    return {
        "stock_data": stock_data,
        "ai_score": ai_score
    }

@router.get("/prices/{stock_symbol}")
async def get_prices(stock_symbol: str, days: int = Query(7, ge=1, le=365)):
    """Get historical OHLC prices for a stock"""
    prices = await get_historical_prices(stock_symbol, days=days)
    if not prices:
        raise HTTPException(status_code=404, detail="Could not fetch prices for this symbol")
    return prices
