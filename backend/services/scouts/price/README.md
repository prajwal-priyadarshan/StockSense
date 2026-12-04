# stocksense_price_scout

StockSense Price Scout: instrument sync and historical daily/minute backfill (PHASE-02 §6.3).

Location: `backend/services/scouts/price` (a service in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `_kite_dates.py` | Shared date parsing for Kite Connect historical-candle rows. |
| `backfill_daily.py` | Historical daily bar backfill (PHASE-02 §6.3.1), provider-neutral via `MarketDataClient`. |
| `backfill_minute.py` | Historical minute bar backfill, looping across the provider's max minute-candle window per request — 60 days on Kite (`docs/archive/broker.md` V4), 30 on An... |
| `corp_actions.py` | Corporate actions storage and adjustment factors (PHASE-02 §6.3.3). |
| `instruments.py` | Instrument master sync (PHASE-02 §6.2): downloads the provider's instrument dump and stores it bitemporally. |
| `main.py` | Price Scout entrypoint (PHASE-02 §6.3): syncs the instrument master and backfills daily/minute bars for the universe. A batch job — run once per day (or on d... |

## Tests

From `backend/`:

```bash
uv run pytest services/scouts/price/tests
```

## Container

A `Dockerfile` is provided. From `backend/` (the build context): `docker build -f services/scouts/price/Dockerfile .`

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
