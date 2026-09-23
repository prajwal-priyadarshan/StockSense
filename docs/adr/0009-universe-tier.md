# ADR 0009: Universe tier for v1

Status: accepted
Date: 2026-09-22 (accepted 2026-09-23)

Context: `docs/README.md` glossary defines three tiers — T1 (watchlist), T2 (Nifty 50), T3
(Nifty 500). The choice gates KiteTicker connection/instrument-limit usage, TimescaleDB volume,
and LLM cost (more names → more evidence items → more agent calls).

Decision: **T2 (Nifty 50)** for v1 — large enough to be a real screener, small enough to keep
TimescaleDB write volume and LLM evidence-extraction cost bounded while the system is being proven
out.

`docs/research/broker.md` (V2) confirms the KiteTicker WebSocket allows **3,000 instruments per
connection, 3 connections per API key**. Nifty 50 uses ~1.7% of a single connection's budget, and
even Nifty 500 (T3) would use only ~17% — so **broker instrument limits do not constrain the tier
choice at either T2 or T3**; a single WebSocket connection comfortably covers T3 too. The tier
decision therefore rests entirely on the other two factors already named in this ADR: TimescaleDB
write volume and LLM evidence-extraction cost, which scale linearly with universe size regardless
of broker headroom. T2 is chosen for v1 to keep both bounded while the belief/evidence pipeline is
unproven; T3 remains a pure config/scale change once the system is validated at T2, not an
architecture change.

Alternatives considered:
- T1 (watchlist only) — safest on cost, but too small to demo a screener meaningfully.
- T3 (Nifty 500) at v1 — broker limits are not a blocker (per V2 finding above), but it inflates
  DB and LLM cost 10x before the system's value is proven at smaller scale.

Consequences: Data-access and stream-engine sizing (Phase 02) is built assuming T2 volume;
switching tiers later is a config/scale change, not a redesign.

Verification notes: Confirmed against `docs/research/broker.md` V2 (2026-09-23). No further
verification needed to accept.
