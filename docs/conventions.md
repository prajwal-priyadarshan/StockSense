# Conventions

Drafted in Phase 00 per `docs/PHASE-00-research-and-bootstrap.md` §6.4. Revisit and amend via ADR
if a later phase needs a change.

## Naming

- **Services**: kebab-case, noun describing responsibility (e.g. `belief-engine`, `risk-warden`).
- **Kafka topics**: `stocksense.<domain>.<event-name>.v<version>` (e.g. `stocksense.market.tick.v1`).
- **Postgres tables**: `snake_case`, singular domain prefix where useful (e.g. `evidence_item`,
  `belief_state`, `order_state`).
- **Python packages**: `stocksense_<package>` under `packages/<package>/src/`.

## Time handling

- Store all timestamps in UTC (`timestamptz` in Postgres, ISO 8601 with offset elsewhere).
- Display in IST (`Asia/Kolkata`) in the web client and logs meant for human reading.
- Never call `datetime.now()` / `time.time()` directly in service code — use the injected `Clock`
  from `packages/clock` so replay can substitute a `ReplayClock`.

## IDs

- UUIDv7 for all generated entity/event IDs (time-ordered, globally unique).

## Logging

- Structured JSON logs. Required fields: `timestamp`, `level`, `service`, `event`, `trace_id`,
  `snapshot_id` (when applicable).

## Error handling

- Fail closed on anything that could affect an order or a number used in a calculation.
- LLM/agent failures degrade to "no edge" / abstention, never to a fabricated number.
- Every event consumer must be idempotent; retries and redelivery must be harmless.

## Commit messages

- Imperative mood, one logical change per commit: `feat: add belief engine scenario projector`.
- Reference the phase or ADR when relevant: `feat(phase-02): stream live ticks into TimescaleDB`.

## Branch strategy

- `main` is always green (CI passing).
- Feature branches per logical change, merged via PR; no direct pushes to `main`.
