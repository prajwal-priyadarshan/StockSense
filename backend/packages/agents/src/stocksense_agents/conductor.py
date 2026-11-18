"""The Conductor: routes one chat message to one intent, or asks a clarifying question (PHASE-05
§6.9, acceptance: ambiguous prompts get a clarifying question).

It never guesses. If no intent, more than one intent, no stock, or more than one stock is named,
it returns a question instead of an answer. It never gives a buy or sell call either: a request for
one is routed to the stock's belief with `advice` set, and the answer states plainly that this is
not advice and shows what the model believes. "Compare A and B" is its own intent and needs two to
five stocks.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass

INTENT_PATTERNS: dict[str, re.Pattern[str]] = {
    "belief": re.compile(r"\b(belie[fv]\w*|probabilit\w*|scenario\w*|outlook|view)\b", re.I),
    "forecast": re.compile(r"\b(forecast\w*|range|interval|predict\w*|quantile\w*)\b", re.I),
    "evidence": re.compile(r"\b(evidence|reason\w*|why|driv\w*)\b", re.I),
    "screener": re.compile(r"\b(screen\w*|top|best|worst|re-?rat\w*|de-?rat\w*|ranking)\b", re.I),
    "compare": re.compile(
        r"\b(compare|comparison|versus|vs\.?|against|difference between)\b", re.I
    ),
    "calibration": re.compile(r"\b(calibrat\w*|accura\w*|track record|coverage|reliab\w*)\b", re.I),
}
ADVICE_PATTERN = re.compile(
    r"\b(should i|shall i|can i|buy|sell|hold|invest(?:ing)? in|worth buying|good buy|"
    r"is it a buy|time to (?:buy|sell))\b",
    re.I,
)
NEEDS_SYMBOL = frozenset({"belief", "forecast", "evidence"})
MAX_COMPARE = 5
HORIZON_PATTERN = re.compile(r"(\d+)\s*(?:day|days|session|sessions|trading)", re.I)
AVAILABLE_HORIZONS = (1, 5, 20)
DEFAULT_HORIZON = 5


@dataclass(frozen=True)
class Route:
    intent: str | None
    symbol: str | None
    horizon: int
    clarify: str | None
    symbols: tuple[str, ...] = ()  # the stocks named, for a comparison
    advice: bool = False  # the user asked what to do; answer with the belief, never a call

    @property
    def answerable(self) -> bool:
        return self.clarify is None


def route(message: str, known_symbols: Collection[str]) -> Route:
    text = message.strip()
    if not text:
        return Route(None, None, DEFAULT_HORIZON, "What would you like to know about a stock?")

    lowered = text.lower()
    intents = [name for name, pattern in INTENT_PATTERNS.items() if pattern.search(lowered)]
    words = {w.upper() for w in re.findall(r"[A-Za-z][A-Za-z&-]{1,19}", text)}
    symbols = sorted(s for s in known_symbols if s.upper() in words)

    if "compare" in intents and len(symbols) >= 2:
        intents = ["compare"]  # naming two stocks and asking to compare is not ambiguous
    advice = ADVICE_PATTERN.search(lowered) is not None
    if advice and not intents:
        # "Should I buy INFY?" is a question about a stock's outlook, not a request for a call.
        if not symbols:
            return Route(None, None, DEFAULT_HORIZON, "Which stock do you mean?", advice=True)
        if len(symbols) > 1:
            return Route(
                None, None, DEFAULT_HORIZON, f"Which one: {' or '.join(symbols)}?", advice=True
            )
        return Route("belief", symbols[0], _horizon(text) or DEFAULT_HORIZON, None, advice=True)

    if not intents:
        return Route(
            None,
            None,
            DEFAULT_HORIZON,
            "I can show a stock's belief, forecast range, evidence, the screener, or how well "
            "the model has been calibrated. Which would you like?",
        )
    if len(intents) > 1:
        options = " or ".join(intents)
        return Route(None, None, DEFAULT_HORIZON, f"Do you want the {options}?")

    intent = intents[0]
    if intent == "compare":
        if not 2 <= len(symbols) <= MAX_COMPARE:
            return Route(
                intent, None, DEFAULT_HORIZON, "Which stocks should I compare? Name two to five."
            )
        return Route(intent, None, _horizon(text) or DEFAULT_HORIZON, None, tuple(symbols))
    horizon = _horizon(text)
    if horizon is None:
        return Route(
            None,
            None,
            DEFAULT_HORIZON,
            "I have beliefs and forecasts for 1, 5 and 20 sessions. Which horizon?",
        )
    if intent in NEEDS_SYMBOL:
        if not symbols:
            return Route(intent, None, horizon, "Which stock do you mean?")
        if len(symbols) > 1:
            return Route(intent, None, horizon, f"Which one: {' or '.join(symbols)}?")
        return Route(intent, symbols[0], horizon, None)
    return Route(intent, None, horizon, None)


def _horizon(text: str) -> int | None:
    """The horizon the user named, or the default when none is named. None means one was named
    that the engine does not produce, so the caller should ask."""
    match = HORIZON_PATTERN.search(text)
    if match is None:
        return DEFAULT_HORIZON
    value = int(match.group(1))
    return value if value in AVAILABLE_HORIZONS else None
