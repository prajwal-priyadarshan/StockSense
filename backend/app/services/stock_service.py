import yfinance as yf
from datetime import datetime, timedelta
from app.db.session import stock_collection, score_collection
from app.db.serializers import serialize_mongo_doc

async def get_stock_data(symbol: str):
    stock = await stock_collection.find_one({"symbol": symbol})
    return serialize_mongo_doc(stock)

async def get_all_stocks():
    stocks = []
    async for stock in stock_collection.find():
        stocks.append(serialize_mongo_doc(stock))
    return stocks

async def get_top_picks():
    # Retrieve stocks with the highest long-term scores
    top_stocks_cursor = score_collection.find().sort("long_term_score", -1).limit(5)
    top_stocks = []
    async for stock in top_stocks_cursor:
        top_stocks.append(serialize_mongo_doc(stock))
    return top_stocks

async def get_historical_prices(symbol: str, days: int = 7):
    """Get historical OHLC data for a stock symbol"""
    try:
        # Add .NS suffix for Indian stocks if not present
        ticker_symbol = symbol if '.NS' in symbol or '.BO' in symbol else f"{symbol}.NS"
        
        # Fetch historical data
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        data = yf.download(ticker_symbol, start=start_date, end=end_date, progress=False)
        
        if data.empty:
            return None
        
        # Convert to list of dicts with ISO format dates
        prices = []
        for date, row in data.iterrows():
            prices.append({
                "date": date.isoformat(),
                "open": round(float(row['Open']), 2),
                "high": round(float(row['High']), 2),
                "low": round(float(row['Low']), 2),
                "close": round(float(row['Close']), 2),
                "volume": int(row['Volume']),
            })
        
        return {
            "symbol": symbol,
            "data": prices,
            "lastUpdated": datetime.now().isoformat()
        }
    except Exception as e:
        print(f"Error fetching historical prices for {symbol}: {str(e)}")
        return None
