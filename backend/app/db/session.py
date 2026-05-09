import motor.motor_asyncio
from app.core.config import settings

client = motor.motor_asyncio.AsyncIOMotorClient(settings.MONGO_DETAILS)
database = client[settings.DB_NAME]

stock_collection = database.get_collection("stocks")
news_collection = database.get_collection("news")
prediction_collection = database.get_collection("predictions")
score_collection = database.get_collection("scores")
