# ADR 0004: Stream processing approach

Status: proposed
Date: 2026-09-22

Context: Phase 02 needs to process live tick/bar streams. A dedicated stream-processing framework
(Flink, Faust, Bytewax) adds operational weight; plain async consumers are simpler but need clear
migration criteria so we don't under- or over-build.

Decision: Start with **plain async consumers** (aiokafka, per ADR-0003) reading topics directly
into services (stream engine, belief engine, etc.). No dedicated stream-processing framework at v1.

Migration criteria (any one triggers a re-evaluation):
- Sustained consumer lag that does not recover within a normal trading session under T1/T2 load.
- Throughput per partition regularly saturating a single consumer instance despite scaling
  partitions/replicas.
- A processing topology (joins/windowing across multiple topics) that becomes hard to reason
  about or test as hand-written async code.

Alternatives considered:
- Adopt a stream framework immediately — rejected: premature for v1 volumes (single-user,
  T1/T2 universe); adds a new runtime and learning curve before we know it's needed.

Consequences: Revisit as its own ADR if a migration-criteria trigger fires; do not silently grow
ad hoc stream-processing logic past what plain consumers can clearly express.

Verification notes: None required to accept; this is a design choice, not an external fact.
