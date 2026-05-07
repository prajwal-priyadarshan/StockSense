from fastapi import APIRouter, HTTPException

from app.db.serializers import serialize_mongo_doc
from app.db.session import score_collection

router = APIRouter()


@router.get("/", summary="List AI scores")
async def list_scores(limit: int = 50):
    limit = max(1, min(limit, 200))
    cursor = score_collection.find().sort("long_term_score", -1).limit(limit)
    scores: list[dict] = []
    async for doc in cursor:
        scores.append(serialize_mongo_doc(doc))
    return scores


@router.get("/{stock_symbol}", summary="Get a stock's latest AI score")
async def get_score(stock_symbol: str):
    doc = await score_collection.find_one({"stock_symbol": stock_symbol})
    if not doc:
        raise HTTPException(status_code=404, detail="Score not found")
    return serialize_mongo_doc(doc)
