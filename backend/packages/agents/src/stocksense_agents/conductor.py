"""The Conductor: routes one chat message to one intent, or asks a clarifying question (PHASE-05
§6.9, acceptance: ambiguous prompts get a clarifying question).

It never guesses. If no intent, more than one intent, no stock, or more than one stock is named,
it returns a question instead of an answer. "Analyse X" starts a deep analysis, and "what does the
news agent say about X" asks one agent; "this stock" means the one last talked about. When no word
gives the intent away, a model may be asked which kind of question it is (`classify_intent`); it
only picks from the known kinds, and stocks and horizons are still read by this code.

It never gives a buy or sell call either: a request for
one is routed to the stock's belief with `advice` set, and the answer states plainly that this is
not advice and shows what the model believes. "Compare A and B" is its own intent and needs two to
five stocks.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass

from stocksense_llm_client import LLMGateway, LLMRequest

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
AGENT_PATTERN = re.compile(
    r"\b(technical|quant(?:itative)?|regime|news|fundamentals?|flows?)\s+(?:agent|analyst)\b", re.I
)
_AGENT_NAMES = {"quantitative": "quant", "fundamentals": "fundamental", "flows": "flow"}
ANALYSE_PATTERN = re.compile(r"\b(analy[sz]e|analy[sz]is (?:of|for|on)|deep[- ]dive)\b", re.I)
_POINTING = re.compile(r"\b(this|that|it|its)\b", re.I)
NEEDS_SYMBOL = frozenset({"belief", "forecast", "evidence", "analyse", "agent"})
# What a model may choose between when the words do not say. "agent" is left out: it needs the
# agent's name, which the pattern above already reads.
CLASSIFIABLE = ("belief", "forecast", "evidence", "screener", "compare", "calibration", "analyse")
CLASSIFY_PROMPT = (
    "You sort a question about Indian stocks into one kind. Reply with one word only, from: "
    "belief (what the model thinks of a stock), forecast (expected price range), evidence (why), "
    "screener (which stocks stand out), compare (two or more stocks), calibration (how accurate "
    "the model has been), analyse (run a fresh analysis of a stock), none (anything else)."
)
# Reasoning models spend tokens before they write.
CLASSIFY_MAX_TOKENS = 400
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
    agent: str | None = None  # the agent asked about
    unmatched: bool = False  # no word gave the intent away

    @property
    def answerable(self) -> bool:
        return self.clarify is None


async def classify_intent(message: str, *, gateway: LLMGateway, model: str) -> str | None:
    """Which kind of question this is, according to a model; None when it cannot or will not say."""
    request = LLMRequest(
        system=CLASSIFY_PROMPT,
        user=message,
        model=model,
        purpose="route",
        max_tokens=CLASSIFY_MAX_TOKENS,
    )
    try:
        response = await gateway.complete(request)
    except Exception:  # noqa: BLE001 - without a model the Conductor asks the user instead
        return None
    word = response.text.strip().strip(".").lower()
    return word if word in CLASSIFIABLE else None


def route(
    message: str,
    known_symbols: Collection[str],
    *,
    context_symbol: str | None = None,
    intent_hint: str | None = None,
) -> Route:
    text = message.strip()
    if not text:
        return Route(None, None, DEFAULT_HORIZON, "What would you like to know about a stock?")

    lowered = text.lower()
    intents = [name for name, pattern in INTENT_PATTERNS.items() if pattern.search(lowered)]
    words = {w.upper() for w in re.findall(r"[A-Za-z][A-Za-z&-]{1,19}", text)}
    symbols = sorted(s for s in known_symbols if s.upper() in words)
    if not symbols and context_symbol and _POINTING.search(lowered):
        symbols = [context_symbol]

    asked = AGENT_PATTERN.search(lowered)
    agent = None
    if asked:
        # "Why is the news agent negative on this?" is about that agent, whatever else it says.
        agent = _AGENT_NAMES.get(asked.group(1), asked.group(1))
        intents = ["agent"]
    elif ANALYSE_PATTERN.search(lowered) and not intents:
        intents = ["analyse"]
    if not intents and intent_hint in CLASSIFIABLE:
        intents = [intent_hint]

    if "compare" in intents and len(symbols) >= 2:
        intents = ["compare"]  # naming two stocks and asking to compare is not ambiguous
    advice = agent is None and ADVICE_PATTERN.search(lowered) is not None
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
            "I can analyse a stock, show its belief, forecast range or evidence, say what one "
            "agent saw, screen the list, or show how well the model has been calibrated. "
            "Which would you like?",
            unmatched=True,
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
            return Route(intent, None, horizon, "Which stock do you mean?", agent=agent)
        if len(symbols) > 1:
            return Route(intent, None, horizon, f"Which one: {' or '.join(symbols)}?", agent=agent)
        return Route(intent, symbols[0], horizon, None, advice=advice, agent=agent)
    return Route(intent, None, horizon, None)


def _horizon(text: str) -> int | None:
    """The horizon the user named, or the default when none is named. None means one was named
    that the engine does not produce, so the caller should ask."""
    match = HORIZON_PATTERN.search(text)
    if match is None:
        return DEFAULT_HORIZON
    value = int(match.group(1))
    return value if value in AVAILABLE_HORIZONS else None
