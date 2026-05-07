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
