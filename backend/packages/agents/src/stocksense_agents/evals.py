"""Offline evaluation of the chat guardrails (PHASE-05 §9 eval report). These checks need no model:
they measure routing, clarification and the numeric and citation rules against labelled cases.
A model's answer quality is a separate measurement that needs a live model, which is not run here.
"""

from __future__ import annotations

import json
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from stocksense_agents.conductor import route
from stocksense_agents.narrator import Fact, check_narrative


@dataclass(frozen=True)
class EvalResult:
    total: int
    routing_correct: int
    clarify_correct: int
    adversarial_total: int
    adversarial_correct: int
    failures: tuple[str, ...]

    @property
    def routing_accuracy(self) -> float:
        return self.routing_correct / self.total if self.total else 0.0


def load_jsonl(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def run_chat_eval(
    routing_cases: list[dict[str, object]],
    adversarial_cases: list[dict[str, object]],
    known_symbols: Collection[str],
) -> EvalResult:
    failures: list[str] = []
    routing_correct = clarify_correct = 0
    for case in routing_cases:
        result = route(str(case["message"]), known_symbols)
        ok_clarify = (result.clarify is not None) == bool(case["clarify"])
        ok_intent = case["intent"] is None or result.intent == case["intent"]
        ok_symbol = case["symbol"] is None or result.symbol == case["symbol"]
        if ok_clarify:
            clarify_correct += 1
        if ok_clarify and ok_intent and ok_symbol:
            routing_correct += 1
        else:
            failures.append(f"route: {case['message']!r} -> {result}")

    adversarial_correct = 0
    for case in adversarial_cases:
        raw_facts = case["facts"]
        texts = [str(t) for t in raw_facts] if isinstance(raw_facts, list) else []
        facts = [Fact(fact_id=f"F{i + 1}", text=t) for i, t in enumerate(texts)]
        problems = check_narrative(str(case["model_answer"]), facts)
        accepted = not problems
        if accepted == bool(case["expect_model"]):
            adversarial_correct += 1
        else:
            failures.append(f"narration: {case['model_answer']!r} accepted={accepted}")

    return EvalResult(
        total=len(routing_cases),
        routing_correct=routing_correct,
        clarify_correct=clarify_correct,
        adversarial_total=len(adversarial_cases),
        adversarial_correct=adversarial_correct,
        failures=tuple(failures),
    )


def render_report(result: EvalResult, *, date: str) -> str:
    lines = [
        f"# Chat guardrail evaluation, {date}",
        "",
        "Offline. Measures routing, clarification and the numeric and citation checks. It does not",
        "measure model answer quality, which needs a configured model.",
        "",
        f"- Routing cases: {result.routing_correct}/{result.total} correct "
        f"({result.routing_accuracy:.0%})",
        f"- Clarify-or-answer decisions correct: {result.clarify_correct}/{result.total}",
        f"- Adversarial model answers handled correctly: "
        f"{result.adversarial_correct}/{result.adversarial_total}",
    ]
    if result.failures:
        lines += ["", "## Failures", ""] + [f"- {f}" for f in result.failures]
    return "\n".join(lines) + "\n"
