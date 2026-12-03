# Runbook: broker token refresh

**Symptom:** the market-data feed or the broker API returns an authentication error, or the daily
login fails.

1. Confirm the failure is authentication, not network. A network failure needs the feed-down
   runbook instead.
2. Log in again through the broker's own login flow. Do not put a password or a TOTP secret in a
   chat, a ticket or a log.
3. Update the access token in the environment file on the machine that runs the services. Restart
   the services with `make stop` and `make run`.
4. Check `make status` and `GET /v1/system/status` (every service ready, feed connected in market hours).

**Note:** the Angel One login was verified on 2026-10-05 (see `docs/PHASE-02-realtime-data.md`
§14.4). The live WebSocket feed has not been verified.
