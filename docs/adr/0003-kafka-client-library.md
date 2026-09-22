# ADR 0003: Kafka client library

Status: proposed
Date: 2026-09-22

Context: The event bus is Redpanda (Kafka-API-compatible). Consumers/producers are async FastAPI
services and Temporal activities, so the client needs solid async support.

Decision: Use **aiokafka**. It is a native asyncio client, so producers/consumers integrate
directly with our async services and Temporal activities without a thread-pool bridge, and its
API maps cleanly onto our idempotent-consumer convention (manual offset commit after successful
processing).

Alternatives considered:
- confluent-kafka (librdkafka bindings) — higher raw throughput and more battle-tested at scale,
  but its callback-based/threaded model requires wrapping for async code, adding complexity we
  don't need at v1 volumes (single-node Redpanda, T1/T2 universe).

Consequences: Revisit if sustained consumer lag or throughput per partition becomes a problem
(see ADR-0004 migration criteria) — confluent-kafka is the fallback if aiokafka's throughput
ceiling is hit.

Verification notes: Confirm aiokafka's current maintenance status and Redpanda compatibility in
`docs/research/tooling.md`.
