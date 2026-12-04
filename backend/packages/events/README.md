# stocksense_events

StockSense events package: producer/consumer wrappers with idempotency, DLQ and tracing.

Location: `backend/packages/events` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `consumer.py` | Event consumer: validation, idempotency, tracing, retry-with-backoff, DLQ (PHASE-01 §6.6.2). |
| `dlq.py` | Dead-letter publishing (PHASE-01 §6.6.2): a poison or unprocessable message goes to `{topic}.dlq` with error context, rather than blocking the partition or b... |
| `idempotency.py` | Consumer idempotency guard: `idem:{group}:{event_id}` in Redis (TRD §8.5, PHASE-01 §6.6.2). |
| `producer.py` | Event producer: builds the envelope, injects the trace context, publishes (PHASE-01 §6.6.1). |
| `tracing.py` | W3C trace-context propagation through the event envelope's `trace` field (TRD §6.1). |

## Tests

From `backend/`:

```bash
uv run pytest packages/events/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
