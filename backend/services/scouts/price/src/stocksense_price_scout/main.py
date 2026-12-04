"""Price Scout entrypoint (PHASE-02 §6.3): syncs the instrument master and backfills daily/minute
bars for the universe. A batch job — run once per day (or on demand), not a persistent service.

The provider comes from `MARKET_DATA_PROVIDER` (default `angelone`, free; `kite` is the paid
option, ADR-0012).

**Unverified against a live account** in this build; see `instruments.py`/`backfill_daily.py`/
`backfill_minute.py` for the specific gaps.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta

from stocksense_clock import LiveClock
from stocksense_config import MarketDataProvider, Settings
from stocksense_data_access import (
    BarsRepository,
    InstrumentsRepository,
    PostgresPool,
    UniversesRepository,
)
from stocksense_domain import Symbol
from stocksense_market_data import MarketDataClient
from stocksense_market_data.angelone import AngelOneClient, AngelOneCredentials, login
from stocksense_market_data.angelone.client import MINUTE_WINDOW_DAYS as ANGEL_MINUTE_WINDOW_DAYS

from stocksense_price_scout.backfill_daily import backfill_daily
from stocksense_price_scout.backfill_minute import MAX_MINUTE_LOOKBACK_DAYS, backfill_minute
from stocksense_price_scout.instruments import sync_instruments


async def run_backfill(
    client: MarketDataClient,
    postgres: PostgresPool,
    universe: list[tuple[int, str]],
    daily_lookback_days: int,
    minute_lookback_days: int,
    now: datetime,
    minute_window_days: int = MAX_MINUTE_LOOKBACK_DAYS,
    *,
    sync: bool = True,
) -> None:
    """Sync the instrument master (unless `sync=False`), then backfill daily and minute bars for
    every `(instrument_token, symbol)` in `universe`.
    """
    if sync:
        await sync_instruments(client, InstrumentsRepository(postgres), known_time=now)

    bars_repo = BarsRepository(postgres)
    to_date: date = now.date()
    daily_from = to_date - timedelta(days=daily_lookback_days)
    minute_from = to_date - timedelta(days=minute_lookback_days)

    for instrument_token, symbol_str in universe:
        symbol = Symbol(symbol_str)
        await backfill_daily(client, bars_repo, instrument_token, symbol, daily_from, to_date, now)
        await backfill_minute(
            client, bars_repo, instrument_token, symbol, minute_from, to_date, minute_window_days
        )


async def load_universe(
    postgres: PostgresPool, universe_name: str, now: datetime
) -> list[tuple[int, str]]:
    """`(instrument_token, symbol)` for the current `app.universes` list; symbols with no synced
    instrument are skipped with a warning rather than aborting the whole backfill."""
    symbols = await UniversesRepository(postgres).current(universe_name, now)
    if not symbols:
        raise SystemExit(f"universe {universe_name!r} is empty - run backend/scripts/seed_universe")
    instruments = InstrumentsRepository(postgres)
    resolved: list[tuple[int, str]] = []
    for symbol in symbols:
        instrument = await instruments.find_by_symbol(Symbol(symbol), now)
        if instrument is None:
            print(f"warning: no instrument for {symbol}, skipping")
            continue
        resolved.append((instrument.instrument_token, symbol))
    return resolved


def build_client(settings: Settings, now: datetime) -> tuple[MarketDataClient, int]:
    """The configured provider's client plus its max minute-candle window in days."""
    if settings.market_data_provider is MarketDataProvider.KITE:
        if not settings.kite_api_key or settings.kite_access_token is None:
            raise SystemExit("KITE_API_KEY and KITE_ACCESS_TOKEN must be set to run Price Scout")
        from kiteconnect import KiteConnect

        kite = KiteConnect(api_key=settings.kite_api_key)
        kite.set_access_token(settings.kite_access_token.get_secret_value())
        return kite, MAX_MINUTE_LOOKBACK_DAYS

    credentials = AngelOneCredentials.from_settings(settings)
    if credentials is None:
        raise SystemExit(
            "ANGEL_API_KEY, ANGEL_CLIENT_CODE, ANGEL_PIN and ANGEL_TOTP_SECRET must be set "
            "to run Price Scout with MARKET_DATA_PROVIDER=angelone"
        )
    session = login(credentials, now)
    return AngelOneClient(session.smart, max_attempts=6), ANGEL_MINUTE_WINDOW_DAYS


def main() -> None:
    settings = Settings()
    postgres = PostgresPool(settings.postgres_dsn)
    clock = LiveClock()
    client, minute_window_days = build_client(settings, clock.now())

    async def run() -> None:
        await postgres.open()
        try:
            await sync_instruments(client, InstrumentsRepository(postgres), known_time=clock.now())
            universe = await load_universe(postgres, "nifty50", clock.now())
            print(f"backfilling {len(universe)} instruments")
            await run_backfill(
                client,
                postgres,
                universe,
                daily_lookback_days=365,
                minute_lookback_days=minute_window_days - 1,
                now=clock.now(),
                minute_window_days=minute_window_days,
                sync=False,
            )
        finally:
            await postgres.close()

    asyncio.run(run())


if __name__ == "__main__":
    main()
