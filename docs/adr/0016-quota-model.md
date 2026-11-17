# ADR 0016: Quota model and enforcement points

Status: proposed (recommendation)
Date: 2026-11-16

Context: One tenant must not degrade others (NFR-15) and metered resources (LLM calls, deep analyses,
symbols) need limits per plan. See `docs/MULTI-TENANCY.md` §8.

Decision:
- Dimensions declared in code with a window and per-plan limit: API requests per minute, WebSocket
  connections, symbols watched, chat turns per day, deep analyses per day, alert rules, alerts per hour,
  storage, trading.
- Counters in Redis at `t:{tenant}:quota:{dim}:{window}`, incremented atomically; the window is encoded in
  the key so expiry is automatic.
- Enforcement at the edge by `@enforces_quota("dimension")`, raising a typed `QuotaExceeded` with limit,
  observed value and reset time. API rate limiting uses a per-tenant and per-user token bucket.
- If Redis state is lost, counters restart at zero and the event is logged visibly (fail open for quota,
  never for authorization).
- Billing is out of scope; plans, quotas and metering form the seam only.

Alternatives considered: counting in Postgres (durable but slow on the hot path); limits only in the
gateway process (breaks with more than one replica).

Consequences: Quota exceeded events feed the `usage` service and the tenant-facing copy in `UI-SPEC.md` §13.
