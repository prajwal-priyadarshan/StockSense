from __future__ import annotations

import logging

from groq import Groq

from agent.parser import parse_scores
from agent.prompt_builder import build_prompt
from config import settings

logger = logging.getLogger(__name__)


def _heuristic_score(context: dict) -> dict:
    rsi = context.get("rsi_14")
    sentiment = context.get("reddit_sentiment", 0.0) or 0.0
    bb_position = context.get("bb_position")
    score = 0

    if rsi is not None:
        if rsi < 30:
            score += 2
        elif rsi > 70:
            score -= 2

    if bb_position is not None:
        if bb_position < 0.2:
            score += 1
        elif bb_position > 0.8:
            score -= 1

    if sentiment > 0.2:
        score += 1
    elif sentiment < -0.2:
        score -= 1

    score = max(-5, min(5, score))
    decision = "BUY" if score >= 2 else "SELL" if score <= -2 else "HOLD"

    return {
        "score_1d": score,
        "score_1w": score,
        "score_1m": score,
        "decision": decision,
        "confidence": "LOW",
        "rationale": "Heuristic fallback score based on RSI, Bollinger position, and sentiment.",
        "raw_response": "",
    }


def score_stock(ticker: str, context: dict) -> dict:
    prompt = build_prompt(context)

    if not settings.GROQ_API_KEY:
        return _heuristic_score(context)

    try:
        client = Groq(api_key=settings.GROQ_API_KEY)
        response = client.chat.completions.create(
            model=settings.LLM_MODEL,
            max_tokens=1500,
            temperature=0.2,
            messages=[
                {"role": "system", "content": "Return only the requested scoring JSON or tagged output."},
                {"role": "user", "content": prompt},
            ],
        )
        full_text = response.choices[0].message.content or ""
        return parse_scores(full_text)
    except Exception as exc:
        # A bad key, a decommissioned model or a rate limit should degrade to
        # heuristic scoring, not 500 the whole /analyze request.
        logger.warning("Groq scoring failed for %s (%s); using heuristic fallback", ticker, exc)
        return _heuristic_score(context)
