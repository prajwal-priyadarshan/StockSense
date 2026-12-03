# stocksense_domain

StockSense domain package: core value types and enums used across all services.

Location: `backend/packages/domain` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `_uuid7.py` | UUIDv7 generation (RFC 9562), portable across Python 3.11+. |
| `bars.py` | OHLCV bar value type and its invariants (TRD §6.2 `market.bars.*`; PHASE-02 property tests: high >= max(open, close), low <= min(open, close), volume non-neg... |
| `enums.py` | Core enums shared across StockSense services. |
| `instruments.py` | Instrument master value type (PHASE-02 §6.2). |
| `types.py` | Core value types shared across StockSense services (ARCHITECTURE §14, PHASE-01 §6.9). |
| `universe.py` | Universe tier and versioned symbol-list types (ADR-0009: T2/Nifty 50 chosen for v1). |

## Tests

From `backend/`:

```bash
uv run pytest packages/domain/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
