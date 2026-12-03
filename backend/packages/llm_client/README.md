# stocksense_llm_client

StockSense LLM gateway (PHASE-05, ADR-0006).

Every model call goes through `LLMGateway`, which enforces the daily budget before a call is made,
caches identical prompts, redacts personal data, and records each call so a replay can reuse the
recorded responses instead of calling a model again.

Location: `backend/packages/llm_client` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `gateway.py` | The LLM gateway: budget, cache, redaction and call recording around one provider. |
| `redact.py` | Redaction of personal and secret-looking data before a prompt leaves the process (PHASE-05 §6.1). It is a best-effort filter for the obvious patterns, not a... |

## Tests

From `backend/`:

```bash
uv run pytest packages/llm_client/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
