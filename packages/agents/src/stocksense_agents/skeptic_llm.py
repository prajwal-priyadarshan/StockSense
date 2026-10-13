"""The Skeptic's LLM narrative critique (PHASE-05 §6.5.2): reads a narrative against the facts
it was built from and flags concerns a careful human reviewer would raise.

Flags only. This never changes a belief's weights or blocks anything - that is the deterministic
Skeptic's job (`stocksense_agents.skeptic.run_skeptic`), whose effects the belief engine enforces
can never raise confidence. An LLM critique is advisory text attached to a deep-analysis report,
nothing more; it cannot even raise confidence by omission, since it only ever adds flags, never
removes or weakens one of the deterministic checks' challenges.

A flag that itself contains recommendation language ("buy", "sell", a price target, a guarantee)
is dropped rather than shown - the same rule the Narrator enforces on its own output
(`stocksense_agents.narrator`), applied here too since nothing guarantees the critique model
obeys its system prompt's "never suggest a trade action" instruction.

No model call is made when `gateway` is None or the call itself fails; `CritiqueResult.source`
records which happened, so a report can say "no LLM critique was available" rather than silently
showing none.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass

from stocksense_llm_client import LLMGateway, LLMRequest

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a sceptical second reviewer reading a stock research narrative alongside the facts "
    "it is based on. List concerns a careful reader would raise: claims not supported by the "
    "facts, evidence that points the other way and was ignored, overconfident language, or a "
    "missing caveat. Output JSON only: a list of short strings, each one concern. Output an "
    "empty list if you find no concerns. Never suggest a trade action, and never invent a number "
    "that is not in the facts."
)
_RECOMMENDATION = re.compile(
    r"\b(buy|sell|hold|accumulate|target price|guaranteed|sure to|will reach)\b", re.IGNORECASE
)


@dataclass(frozen=True)
class CritiqueResult:
    flags: tuple[str, ...]
    rejected: tuple[str, ...]  # flags the model produced but that violated a guardrail
    source: str  # "llm" or "unavailable"


def _parse_flags(text: str) -> tuple[str, ...]:
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError("expected a JSON list of flag strings")
    return tuple(str(item) for item in data)


async def critique_narrative(
    narrative: str, facts_text: str, *, gateway: LLMGateway | None, model: str
) -> CritiqueResult:
    if gateway is None:
        return CritiqueResult((), (), "unavailable: no model configured")
    request = LLMRequest(
        system=SYSTEM_PROMPT,
        user=f"Facts:\n{facts_text}\n\nNarrative:\n{narrative}",
        model=model,
        purpose="critique",
        max_tokens=400,
    )
    try:
        response = await gateway.complete(request)
        raw_flags = _parse_flags(response.text)
    except Exception as exc:  # noqa: BLE001 - any failure degrades to "no critique available"
        logger.warning("skeptic_llm_critique_failed", exc_info=True)
        return CritiqueResult((), (), f"unavailable: {type(exc).__name__}")

    flags = tuple(f for f in raw_flags if not _RECOMMENDATION.search(f))
    rejected = tuple(f for f in raw_flags if _RECOMMENDATION.search(f))
    return CritiqueResult(flags, rejected, "llm")
