"""The Narrator: explains a belief in plain language from facts the code computed (PHASE-05 §6.7).

The model receives numbered facts and may only phrase them. Its answer is checked before it is
shown: every number must be supported by a fact, and every citation must name a fact that exists.
If a check fails, or the model cannot be reached, the deterministic template is shown instead and
the reason is recorded. The template is never empty, so a stock page always has a true statement.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from stocksense_llm_client import LLMGateway, LLMRequest

from stocksense_agents.numbers import unsupported_numbers

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You explain a stock's computed belief to a retail reader. Use only the numbered facts. "
    "Cite each fact you use as [F1], [F2] and so on. Do not introduce any number that is not in "
    "the facts, do not predict prices, and do not recommend a trade. Re-rating, range-bound and "
    "de-rating are the model's own scenario probabilities for the stock's price over the stated "
    "horizon, not analyst opinions: never mention analysts, upgrades or downgrades unless a fact "
    "does."
)
_CITATION = re.compile(r"\[F(\d+)\]")
# The Narrator explains; it never recommends a trade or promises an outcome.
_RECOMMENDATION = re.compile(
    r"\b(buy|sell|hold|accumulate|target price|guaranteed|sure to|will reach)\b", re.IGNORECASE
)


# Words that would attribute the numbers to a source the facts never name. The numbers can all be
# right while the story is invented (the scenario probabilities are the model's, not analysts'),
# which the number check cannot see. Allowed only when a fact itself uses the word.
_INVENTED_SOURCE = re.compile(r"\b(analysts?|upgrad\w*|downgrad\w*|brokerages?)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Fact:
    fact_id: str  # "F1", "F2", ...
    text: str  # a sentence with its numbers already formatted


@dataclass(frozen=True)
class Narrative:
    text: str
    source: str  # "llm" or "template"
    reasons: tuple[str, ...] = ()  # why the template was used, or empty for a model answer


_BOLD = re.compile(r"\*\*(.+?)\*\*", re.S)
_BULLET = re.compile(r"^[ \t]*[*-][ \t]+", re.M)


def plain_text(text: str) -> str:
    """A model's answer without its markdown marks: the screens show the text as it is."""
    return _BULLET.sub("", _BOLD.sub(r"\1", text)).strip()


def template_narrative(facts: list[Fact]) -> str:
    """The deterministic fallback: each fact as a sentence, in order, with its citation."""
    return " ".join(f"{fact.text} [{fact.fact_id}]" for fact in facts)


def _fact_block(facts: list[Fact]) -> str:
    return "\n".join(f"{fact.fact_id}: {fact.text}" for fact in facts)


def check_narrative(text: str, facts: list[Fact]) -> list[str]:
    """Problems with a model answer: unsupported numbers, and citations to missing facts."""
    known = {fact.fact_id for fact in facts}
    problems = [f"unsupported number {n}" for n in unsupported_numbers(text, _fact_block(facts))]
    for cited in _CITATION.findall(text):
        if f"F{cited}" not in known:
            problems.append(f"citation to unknown fact F{cited}")
    for word in sorted({m.group(0).lower() for m in _RECOMMENDATION.finditer(text)}):
        problems.append(f"recommendation language: {word}")
    in_facts = {m.group(0).lower() for m in _INVENTED_SOURCE.finditer(_fact_block(facts))}
    for word in sorted({m.group(0).lower() for m in _INVENTED_SOURCE.finditer(text)} - in_facts):
        problems.append(f"unsupported term: {word}")
    return problems


# Reasoning models spend part of this on thinking before they write; 300 left them nothing to
# answer with. Output is still short because the prompt asks for a few sentences.
NARRATE_MAX_TOKENS = 900
MIN_ANSWER_CHARS = 20


async def narrate(facts: list[Fact], *, gateway: LLMGateway | None, model: str) -> Narrative:
    fallback = template_narrative(facts)
    if gateway is None:
        return Narrative(fallback, "template", ("no model configured",))
    request = LLMRequest(
        system=SYSTEM_PROMPT,
        user=_fact_block(facts),
        model=model,
        purpose="narrate",
        max_tokens=NARRATE_MAX_TOKENS,
    )
    try:
        response = await gateway.complete(request)
    except Exception as exc:
        # Any failure (budget stop, network, bad response) falls back to the template, and the
        # reason is kept so the page can say why the plain version is shown.
        return Narrative(fallback, "template", (f"model unavailable: {type(exc).__name__}",))
    if len(response.text.strip()) < MIN_ANSWER_CHARS:
        # An empty or near-empty reply is a failed call, not an answer: it would otherwise pass the
        # number and citation checks because it contains nothing to check.
        return Narrative(fallback, "template", ("model returned no usable text",))
    problems = check_narrative(response.text, facts)
    if problems:
        # The stored message keeps only the fallback, so keep the rejected text here: a recurring
        # rejection cannot be diagnosed without seeing what the model wrote.
        logger.warning(
            "narrative_rejected", extra={"problems": problems, "text": response.text[:2000]}
        )
        return Narrative(fallback, "template", tuple(problems))
    return Narrative(plain_text(response.text), "llm")
