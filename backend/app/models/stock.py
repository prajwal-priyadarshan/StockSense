from pydantic import BaseModel, Field

class Score(BaseModel):
    score: float = Field(..., description="AI score from -5 to +5")
    recommendation: str = Field(..., description="E.g., Strong Buy, Buy, Hold, Sell, Strong Sell")

class StockAnalysis(BaseModel):
    stock_symbol: str
    short_term_score: Score
    long_term_score: Score
    summary: str

class StockDB(BaseModel):
    symbol: str
    name: str
    market: str # NSE or BSE
