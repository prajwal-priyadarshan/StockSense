"""Price Scout entrypoint (PHASE-02 §6.3): syncs the instrument master and backfills daily/minute
bars for the universe. A batch job — run once per day (or on demand), not a persistent service.

**Unverified against a live account** in this build; see `instruments.py`/`backfill_daily.py`/
`backfill_minute.py` for the specific gaps.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta

from kiteconnect import KiteConnect
from stocksense_clock import LiveClock
from stocksense_config import Settings
from stocksense_data_access import BarsRepository, InstrumentsRepository, PostgresPool
from stocksense_domain import Symbol

from stocksense_price_scout.backfill_daily import backfill_daily
from stocksense_price_scout.backfill_minute import backfill_minute
from stocksense_price_scout.instruments import sync_instruments


async def run_backfill(
    kite: KiteConnect,
    postgres: PostgresPool,
    universe: list[tuple[int, str]],
    daily_lookback_days: int,
    minute_lookback_days: int,
    now: datetime,
) -> None:
    """Sync the instrument master, then backfill daily and minute bars for every
    `(instrument_token, symbol)` in `universe`.
    """
    instruments_repo = InstrumentsRepository(postgres)
    await sync_instruments(kite, instruments_repo, known_time=now)

    bars_repo = BarsRepository(postgres)
    to_date: date = now.date()
    daily_from = to_date - timedelta(days=daily_lookback_days)
    minute_from = to_date - timedelta(days=minute_lookback_days)

    for instrument_token, symbol_str in universe:
        symbol = Symbol(symbol_str)
        await backfill_daily(kite, bars_repo, instrument_token, symbol, daily_from, to_date)
        await backfill_minute(kite, bars_repo, instrument_token, symbol, minute_from, to_date)


def main() -> None:
    settings = Settings()
    if not settings.kite_api_key or settings.kite_access_token is None:
        raise SystemExit("KITE_API_KEY and KITE_ACCESS_TOKEN must be set to run Price Scout")

    kite = KiteConnect(api_key=settings.kite_api_key)
    kite.set_access_token(settings.kite_access_token.get_secret_value())
    postgres = PostgresPool(settings.postgres_dsn)
    clock = LiveClock()

    async def run() -> None:
        await postgres.open()
        try:
            # TODO(PHASE-02 §6.2.3): read from `app.universes` once it's populated; empty for now.
            universe: list[tuple[int, str]] = []
            await run_backfill(
                kite,
                postgres,
                universe,
                daily_lookback_days=365,
                minute_lookback_days=59,
                now=clock.now(),
            )
        finally:
            await postgres.close()

    asyncio.run(run())


if __name__ == "__main__":
    main()
