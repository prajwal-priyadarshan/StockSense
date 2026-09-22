from __future__ import annotations

import re

SCORES_RE = re.compile(
    r"===SCORES_START===\s*"
    r"score_1d:\s*([+-]?\d+)\s*"
    r"score_1w:\s*([+-]?\d+)\s*"
    r"score_1m:\s*([+-]?\d+)\s*"
    r"decision:\s*(BUY|HOLD|SELL)\s*"
    r"confidence:\s*(LOW|MEDIUM|HIGH)\s*"
    r"===SCORES_END===",
    re.IGNORECASE,
)


def parse_scores(text: str) -> dict:
    match = SCORES_RE.search(text)
    if not match:
        raise ValueError("Could not parse scores block from LLM response")

    return {
        "score_1d": int(match.group(1)),
        "score_1w": int(match.group(2)),
        "score_1m": int(match.group(3)),
        "decision": match.group(4).upper(),
        "confidence": match.group(5).upper(),
        "rationale": text[: match.start()].strip(),
        "raw_response": text,
    }
