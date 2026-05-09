from __future__ import annotations

from anthropic import Anthropic

from agent.parser import parse_scores
from agent.prompt_builder import build_prompt
from config import settings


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

    if not settings.ANTHROPIC_API_KEY:
        return _heuristic_score(context)

    client = Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )

    full_text = ""
    for block in response.content:
        if getattr(block, "type", None) == "text":
            full_text += block.text

    return parse_scores(full_text)
