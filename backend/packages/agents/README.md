# stocksense_agents

StockSense agent guardrails (PHASE-05). LLM output is never trusted as data: quotes must be
verbatim, numbers must come from the facts the code computed, and every claim is checkable.

Location: `backend/packages/agents` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `conductor.py` | The Conductor: routes one chat message to one intent, or asks a clarifying question (PHASE-05 §6.9, acceptance: ambiguous prompts get a clarifying question). |
| `evals.py` | Offline evaluation of the chat guardrails (PHASE-05 §9 eval report). These checks need no model: they measure routing, clarification and the numeric and cita... |
| `event_analyst.py` | The Event Analyst: LLM extraction of candidate evidence from a news/filing document (PHASE-05 §6.3). |
| `facts.py` | Turn computed results into the numbered facts the Narrator may cite (PHASE-05 §6.7). |
| `narrator.py` | The Narrator: explains a belief in plain language from facts the code computed (PHASE-05 §6.7). |
| `numbers.py` | Numeric post-validation for LLM text (PHASE-05 §6.7, acceptance: 100% of numbers trace to the computed facts). The model may phrase a result but may not intr... |
| `proposal_sanity.py` | The Skeptic's proposal sanity check (PHASE-05 §6.5.1, PHASE-07 §15 handoff: "the Skeptic `proposal_sanity` stub to implement fully"). |
| `quotes.py` | Quote validation for LLM-extracted evidence (PHASE-05 §6.3, acceptance: fabricated quotes are rejected). |
| `skeptic.py` | The Skeptic's code checks (TRD §11, PHASE-05 §6.8). Each check looks at a belief and may raise a challenge. A challenge can lower a source's weight, widen th... |
| `skeptic_llm.py` | The Skeptic's LLM narrative critique (PHASE-05 §6.5.2): reads a narrative against the facts it was built from and flags concerns a careful human reviewer wou... |

## Tests

From `backend/`:

```bash
uv run pytest packages/agents/tests
```

Project-level gaps for this component are tracked in [`REMAINING-WORK.md`](../../../REMAINING-WORK.md).
