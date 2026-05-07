from fastapi import APIRouter, HTTPException
from app.services.stock_service import get_stock_data, get_all_stocks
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
