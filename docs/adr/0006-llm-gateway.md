# ADR 0006: LLM gateway

Status: proposed — revisit once provider/model choice for v1 is finalised
Date: 2026-09-22

**Implementation note (2026-11-16):** LiteLLM is not used. `packages/llm_client` is a hand-written, in-process
gateway over an OpenAI-compatible HTTP provider (so the Groq free tier works), with a daily budget hard stop,
prompt caching, redaction and call recording. It is a library, not a separate egress service. Decide whether to
accept this design (and amend TRD §5.5) or move to LiteLLM (REMAINING-WORK F-01, F-10, A-09).

Context: All LLM calls need consistent routing, per-day budget enforcement (NFR-11), and caching,
across agents (PydanticAI, ADR-0005) and the chat surface.

Decision: Use **LiteLLM** as the gateway. It gives provider-agnostic routing, budget/rate-limit
hooks, and response caching out of the box, avoiding a custom gateway we'd otherwise have to build
and maintain just to get NFR-11 (hard budget stop) and Langfuse tracing integration.

Alternatives considered:
- Custom thin gateway — full control over budget-enforcement semantics, but duplicates
  functionality LiteLLM already provides; only worth it if LiteLLM's budget/cache model proves too
  rigid once Phase 05 is underway.

Consequences: Provider/model selection (which models per agent role) is a separate, later
decision once v1 scope and cost targets are clearer — not part of this ADR.

Verification notes: Confirm LiteLLM's current budget-enforcement and caching behaviour matches
NFR-11 in `docs/research/tooling.md` before Phase 05.
