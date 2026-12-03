# stocksense_clock

StockSense clock package: the `Clock` abstraction and its live/replay implementations.

Location: `backend/packages/clock` (a package in the uv workspace).

## Modules

| Module | Purpose |
|---|---|
| `base.py` | The Clock abstraction (ARCHITECTURE §3.4, PHASE-01 §6.4). |
| `calendar.py` | NSE equity trading-session calendar (docs/research/exchange-data.md, V14). |
| `live.py` | `LiveClock` — wall time, used in production (local/paper/live environments). |
| `replay.py` | `ReplayClock` — time advanced explicitly by the replay harness (`replay/player.py`). |

## Tests

From `backend/`:

```bash
uv run pytest packages/clock/tests
```

The project plan, including what is left for this component, is [`MULTI-AGENT-PLATFORM-PLAN.md`](../../../docs/MULTI-AGENT-PLATFORM-PLAN.md).
