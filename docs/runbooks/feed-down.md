# Runbook: market-data feed down

**Symptom:** `GET /v1/system/status` reports `feed_status` as `down` or `unknown`, the dashboard shows
the feed dot as down, or `GET :8002/readyz` on the tick ingestor returns 503.

The gateway reports `down` when the tick ingestor has not refreshed `status:feed` in Redis for about 15
seconds (three missed 5-second beats), and `unknown` when nothing usable was written. A stale value is never
shown as `up`.

1. Check `make status`. If the tick ingestor is not running, start it (`make run`) and recheck.
2. If it runs but `/readyz` fails, read its checks in the response body. If the ingestor started in
   health-only mode, it has no usable broker credentials: follow `token-refresh.md`.
3. If authentication is fine and the connection still drops, the broker side is down: wait and
   let the ingestor's back-off reconnect (it retries by itself). Note that the Angel One WebSocket has never been verified to deliver a tick
   (REMAINING-WORK X-01), so a feed that connects and is then closed by the server is a known open fault, not
   a new incident.
4. While the feed is down, bars and features stop updating. The screener and beliefs shown are stale; the UI
   marks their age.
5. When the feed returns, look for gaps: the ingestor emits gap events on `market.gap.detected`. Backfill the missed
   minutes with the price scout before the next session.
6. Check `make status` and `GET /v1/system/status` (every service ready, feed connected in market hours).

**Status:** written 2026-11-16, not yet walked through.
