from pydantic import BaseModel, Field
from typing import Optional

class StockSchema(BaseModel):
    symbol: str = Field(...)
    name: str = Field(...)
    market_cap: float = Field(...)
    sector: str = Field(...)
    
    class Config:
        json_schema_extra = {
            "example": {
                "symbol": "RELIANCE.NS",
                "name": "Reliance Industries",
                "market_cap": 15000000000000,
                "sector": "Energy"
            }
        }

class AIScoreSchema(BaseModel):
    stock_symbol: str = Field(...)
    short_term_score: int = Field(..., ge=-5, le=5)
    long_term_score: int = Field(..., ge=-5, le=5)
    recommendation: str = Field(...) # e.g., "Strong Buy", "Buy", "Hold", "Sell", "Strong Sell"
    analysis_summary: str = Field(...)

    class Config:
        json_schema_extra = {
            "example": {
                "stock_symbol": "RELIANCE.NS",
                "short_term_score": 4,
                "long_term_score": 5,
                "recommendation": "Strong Buy",
                "analysis_summary": "The company shows strong fundamentals and positive market sentiment..."
            }
        }
