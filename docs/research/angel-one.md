# Research: Angel One SmartAPI (free market data) — ADR-0012

Status: **Partially verified.** The public instrument file and the official SDK source were read
directly, and login plus historical candles were exercised with a real account (below). Live
WebSocket ticks are still untested, and pricing/limits come from Angel One's public forum/docs via
search. Re-check before relying on any number here. Date checked: 2026-09-24.

## Verified with a live account (2026-09-24, after market close)

- **TOTP login** through `stocksense_market_data.angelone.login` succeeded with the four `ANGEL_*`
  settings; a JWT and feed token were returned.
- **Historical candles** through `AngelOneClient.historical_data` (RELIANCE, token 2885, NSE):
  1,813 one-minute candles over 5 sessions and 8 daily candles came back, parsed into tz-aware IST
  datetimes with prices already in rupees (e.g. day close 1219.2) and integer volumes — the
  mapping in `mapping.candle_to_dict` is correct as written. The app's API key can fetch data.

## Verified directly (by reading the artefact)

- **Instrument master** — public, no auth: `https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json`
  (~35 MB, ~150k rows). NSE cash equities are rows with `exch_seg="NSE"`, `instrumenttype=""` and
  `symbol` ending `-EQ` (2,692 rows); indices are `instrumenttype="AMXIDX"`. Row shape:
  `token, symbol, name, expiry, strike, lotsize, instrumenttype, exch_seg, tick_size, freeze_qty`.
  `tick_size` is in **paise** (`"10.000000"` = ₹0.10). No ISIN column. All 2,692 rows map to valid
  `stocksense_domain.Instrument` objects (`tests` cover representative real rows).
- **WebSocket 2.0** (`smartapi-python` `SmartWebSocketV2`, endpoint
  `wss://smartapisocket.angelone.in/smart-stream`): `connect()` blocks in `run_forever`;
  `subscribe(correlation_id, mode, [{"exchangeType": 1, "tokens": ["2885"]}])`; modes 1 LTP,
  2 QUOTE, 3 SNAP_QUOTE, 4 DEPTH; exchange types 1 NSE_CM, 2 NSE_FO, 3 BSE_CM, …. Parsed message
  fields: `exchange_type`, `token` (string), `exchange_timestamp` (epoch ms),
  `last_traded_price` (integer), and in QUOTE/SNAP_QUOTE `volume_trade_for_the_day`,
  open/high/low/close. `correlation_id` is a 10-character alphanumeric string.
- **Login** (`SmartConnect.generateSession(clientCode, password, totp)`): returns profile data
  including `jwtToken` (already prefixed `Bearer `), `refreshToken`, `feedToken`.
- **Historical** (`SmartConnect.getCandleData({exchange, symboltoken, interval, fromdate, todate})`):
  candles are `[timestamp, open, high, low, close, volume]`.
- The SDK installs and imports on Python 3.14 (`smartapi-python` 1.5.5). Importing it logs a
  harmless IP-lookup warning; instantiating the WebSocket class creates a `logs/<date>/app.log`
  under the working directory (`logs/` is git-ignored).

## From public docs/forum, NOT verified with an account

| Item | Finding | Source |
|---|---|---|
| Cost | Free API and market data for Angel One account holders | [SmartAPI forum](https://smartapi.angelone.in/smartapi/forum/topic/4012/release-note-free-historical-data-access-for-indices-nse-nfo-bse-bfo-mcx-and-cds-with-smartapi) |
| WebSocket | 1,000 instruments per connection, 3 connections per client code | [SmartAPI forum](https://smartapi.angelone.in/smartapi/forum/topic/5048/number-of-websocket-per-user) |
| Historical limits | 1-minute: 30 days/request (≤8,000 candles); 3-min 60; 5/10-min 100; 15/30-min 200; 1-hour 400; day 2,000 | [SmartAPI forum](https://smartapi.angelone.in/smartapi/forum/topic/4012/release-note-free-historical-data-access-for-indices-nse-nfo-bse-bfo-mcx-and-cds-with-smartapi) |
| Rate limits | ~3 historical requests/second (the adapter sleeps 0.4 s per call and retries "access rate" rejections) | [SmartAPI forum](https://smartapi.angelone.in/smartapi/forum/topic/4387/changes-in-api-rate-limit) |

## Open questions to settle on the first live run

1. **Price scaling** — streamed `last_traded_price` is assumed to be integer paise for NSE cash
   (`/100`). Confirm against a live tick for a known stock.
2. **Session behaviour** — does a second `generateSession` (tick ingestor + Price Scout each log
   in) invalidate the first session's tokens? If so, share one session or stagger the jobs.
3. **Total 1-minute lookback** — the 30-day figure is per request; how far back does the data go?
4. **Reconnect behaviour** — the SDK's own `_on_error` retry sleeps on the socket thread; watch the
   gap detector during a real disconnect.
5. **Static-IP rule** — the "Add App" form (seen 2026-09-24) requires a *Primary Static IP* and
   rejects `localhost`/plain-HTTP redirect URLs (HTTPS domain required). Angel's announcement says the IP
   is enforced only for order and GTT calls, "for APIs other than Orders & GTT, using a static IP is
   not mandatory" ([forum](https://smartapi.angelone.in/smartapi/forum/topic/5352/static-ip-based-api-keys-now-live-old-flow-still-supported-temporarily)),
   so a data-only app should work from a changing home IP. Confirm on the first live run, and note
   that placing orders later (Phase 08) will need a real static IP (VPS/cloud) registered on the app.
6. **Terms of use** — confirm recording ticks for personal replay/backtest is permitted.
