# ADR 0009: Universe tier for v1

Status: proposed — **blocked on `docs/research/broker.md` (V2: WebSocket instrument limits)**
Date: 2026-09-22

Context: `docs/README.md` glossary defines three tiers — T1 (watchlist), T2 (Nifty 50), T3
(Nifty 500). The choice gates KiteTicker connection/instrument-limit usage, TimescaleDB volume,
and LLM cost (more names → more evidence items → more agent calls).

Decision: Provisionally **T2 (Nifty 50)** for v1 — large enough to be a real screener, small
enough to stay comfortably under typical single-connection WebSocket instrument limits without
needing multiple API keys/connections, and keeps LLM evidence-extraction volume and cost bounded
while the system is being proven out. **Must be confirmed once V2 is verified** — if Kite's
per-connection instrument limit is far higher than assumed, T3 (Nifty 500) may be viable at v1
with no architecture change (design keeps T3 possible later, per Phase 00 risk mitigation).

Alternatives considered:
- T1 (watchlist only) — safest on cost/limits but too small to demo a screener meaningfully.
- T3 (Nifty 500) at v1 — most complete, but risks hitting broker limits and inflates LLM cost
  before the system's value is proven at smaller scale.

Consequences: Data-access and stream-engine sizing (Phase 02) is built assuming T2 volume;
switching tiers later is a config/scale change, not a redesign.

Verification notes: Finalise after `docs/research/broker.md` V2 is filled in.
