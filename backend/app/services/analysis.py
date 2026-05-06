import random
from app.models.stock import StockAnalysis, Score

# Placeholder for a real AI/LLM client (e.g., OpenAI, LangChain)
# from app.services.ai_client import get_ai_score

async def get_stock_analysis(stock_symbol: str) -> StockAnalysis:
    """
    Performs AI-based analysis on a stock.
    In a real-world scenario, this would:
    1. Fetch real-time stock data (e.g., from an NSE/BSE API).
    2. Fetch company news, fundamentals, and technical indicators.
    3. Use an AI model (LLM) to process this data and generate scores.
    """
    # Simulate AI scoring
    short_term_score = round(random.uniform(-5, 5), 2)
    long_term_score = round(random.uniform(-5, 5), 2)
    
    # Simulate AI-generated summary
    summary = f"AI analysis for {stock_symbol.upper()}: Based on current market trends and technical indicators, the short-term outlook is promising. Long-term potential is stable but subject to market volatility."

    return StockAnalysis(
        stock_symbol=stock_symbol.upper(),
        short_term_score=Score(score=short_term_score, recommendation=_get_recommendation(short_term_score)),
        long_term_score=Score(score=long_term_score, recommendation=_get_recommendation(long_term_score)),
        summary=summary
    )

async def get_top_picks() -> list:
    """
    Gets top stock picks from the database or a cached list.
    """
    # This would typically query a 'top_picks' collection in the database
    return ["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK"]

def _get_recommendation(score: float) -> str:
    if score > 3:
        return "Strong Buy"
    elif score > 1:
        return "Buy"
    elif score > -1:
        return "Hold"
    elif score > -3:
        return "Sell"
    else:
        return "Strong Sell"
