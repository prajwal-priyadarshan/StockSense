import json
import re
from typing import Any

from groq import Groq

try:
    from openai import OpenAI  # optional fallback
except Exception:  # pragma: no cover
    OpenAI = None  # type: ignore

from app.core.config import settings
from app.db.session import score_collection
from app.models.stock import AIScoreSchema

_JSON_RE = re.compile(r"\{[\s\S]*\}")


def _clamp_score(value: Any) -> int:
    try:
        parsed = int(value)
    except Exception:
        parsed = 0
    return max(-5, min(5, parsed))


def _extract_json_object(text: str) -> dict[str, Any]:
    """Best-effort extraction of a JSON object from model output."""
    match = _JSON_RE.search(text)
    if not match:
        raise ValueError("No JSON object found in model output")
    return json.loads(match.group(0))

async def get_ai_score(stock_symbol: str) -> dict:
    """
    Analyzes a stock using an AI model and returns a score.
    This is a placeholder for a more complex AI/LLM agent system.
    """
    # In a real system, you would fetch news, financial data, etc.
    # and feed it to a LangChain agent or a fine-tuned model.
    
    # For now, we'll simulate an AI analysis with a simple prompt.
    system = (
        "You are Stock Sense AI, an assistant for Indian stock market (NSE/BSE). "
        "Return ONLY a valid JSON object. No markdown, no extra text."
    )
    user = (
        f"Analyze the stock symbol: {stock_symbol}. "
        "Return JSON with keys: "
        "stock_symbol (string), short_term_score (int -5..+5), long_term_score (int -5..+5), "
        "recommendation (one of: Strong Buy, Buy, Hold, Sell, Strong Sell), analysis_summary (string)."
    )

    try:
        result: dict[str, Any] | None = None

        if settings.LLM_PROVIDER.lower() == "groq":
            if not settings.GROQ_API_KEY:
                raise ValueError("GROQ_API_KEY is not set")
            client = Groq(api_key=settings.GROQ_API_KEY)
            completion = client.chat.completions.create(
                model=settings.LLM_MODEL,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=0.4,
                max_tokens=300,
            )
            content = completion.choices[0].message.content or ""
            result = _extract_json_object(content)

        elif settings.LLM_PROVIDER.lower() == "openai":
            if not settings.OPENAI_API_KEY:
                raise ValueError("OPENAI_API_KEY is not set")
            if OpenAI is None:
                raise RuntimeError("openai package is not available")

            client = OpenAI(api_key=settings.OPENAI_API_KEY)
            chat = client.chat.completions.create(
                model=settings.LLM_MODEL,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=0.4,
                max_tokens=300,
            )
            content = chat.choices[0].message.content or ""
            result = _extract_json_object(content)
        else:
            raise ValueError("Unsupported LLM_PROVIDER. Use 'groq' or 'openai'.")

        payload = {
            "stock_symbol": str(result.get("stock_symbol") or stock_symbol),
            "short_term_score": _clamp_score(result.get("short_term_score")),
            "long_term_score": _clamp_score(result.get("long_term_score")),
            "recommendation": str(result.get("recommendation") or "Hold"),
            "analysis_summary": str(result.get("analysis_summary") or ""),
        }

        score = AIScoreSchema(**payload)
        await score_collection.update_one(
            {"stock_symbol": score.stock_symbol},
            {"$set": score.dict()},
            upsert=True,
        )

        return payload

    except Exception as e:
        print(f"Error during AI analysis: {e}")
        return {"error": "AI analysis failed."}
