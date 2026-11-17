# ADR 0005: Agent framework

Status: accepted
Date: 2026-09-22 (accepted 2026-09-23)

**Implementation note (2026-11-16):** `packages/agents` does not use PydanticAI. The agents are hand-written
with Pydantic models, quote and numeric validation, and a deterministic fallback. Decide whether to adopt
PydanticAI or to supersede this ADR with the hand-written design (tracked as REMAINING-WORK F-10).

Context: Phase 05 introduces LLM agents (Conductor, Analysts, Skeptic, Narrator) that run inside
Temporal activities and must produce structured, validated output — never raw text used as a
number.

Decision: Use **PydanticAI**. Its structured-output-by-default model matches Pydantic v2 schemas
already used for events and APIs (TRD §2), and it plugs into an LLM gateway (ADR-0006) with
minimal glue code compared to hand-rolled tool-calling loops.

Alternatives considered:
- Plain Python tool-calling inside Temporal activities — more control, no extra dependency, but
  we would re-implement structured-output validation and retry-on-invalid-schema logic that
  PydanticAI already provides.

Consequences: Agents are defined as PydanticAI `Agent` instances with typed result models drawn
from `packages/schemas`; the Skeptic and Auditor consume the same typed outputs.

Verification notes: `docs/research/tooling.md` confirms PydanticAI reached API-stability ("v1")
in Sep 2025 with a backward-compatible API guarantee, MIT-licensed, actively maintained by the
Pydantic team. No Temporal-specific incompatibility found; as plain Python objects, PydanticAI
`Agent` calls run inside Temporal activities like any other Python code (confirmed at
implementation in Phase 05).
