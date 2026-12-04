# stocksense_market_data

StockSense market-data package: provider-neutral interfaces and the free Angel One adapter.

Location: `backend/packages/market_data` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `angelone/__init__.py` | Angel One SmartAPI adapter (free market data) - ADR-0012. |
| `angelone/client.py` | Angel One instrument master + historical candles behind `MarketDataClient`. |
| `angelone/feed.py` | Angel One SmartAPI WebSocket 2.0 tick feed behind `TickFeed`. |
| `angelone/mapping.py` | Pure mappings from Angel One SmartAPI payloads to StockSense's canonical market-data shapes (see `stocksense_market_data.protocols`). |
| `angelone/session.py` | Angel One SmartAPI login (TOTP-based, no browser step). |
| `protocols.py` | Provider-neutral market-data interfaces (ADR-0012). |

## Tests

From `backend/`:

```bash
uv run pytest packages/market_data/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
