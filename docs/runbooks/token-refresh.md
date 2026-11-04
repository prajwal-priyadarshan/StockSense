# Runbook: broker token refresh

**Symptom:** the market-data feed or the broker API returns an authentication error, or the daily
login fails.

1. Confirm the failure is authentication, not network. A network failure needs the broker-outage
   runbook instead.
2. Log in again through the broker's own login flow. Do not put a password or a TOTP secret in a
   chat, a ticket or a log.
3. Update the access token in the environment file on the machine that runs the services. Restart
   the services with `make stop` and `make run`.
4. Run `backend/scripts/pre_session_check`. The daily-bars check should pass once the feed is back.

**Note:** the Angel One login was verified on 2026-10-05 (see `docs/PHASE-02-realtime-data.md`
§14.4). The live WebSocket feed has not been verified.
