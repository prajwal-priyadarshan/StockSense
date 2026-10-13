"""News Scout entrypoint (PHASE-05 §6.2): a batch job, run on a poll cadence (e.g. every few
minutes during market hours), not a persistent service - the same shape as the Price Scout.

Requires `NEWS_SCOUT_FEED_URL` to be set to a feed you've checked the terms of (see the package
docstring and `.env.example`). Without it, this exits without fetching anything rather than
guessing a default.
"""

from __future__ import annotations

import asyncio

import httpx
from stocksense_clock import LiveClock
from stocksense_config import Settings
from stocksense_data_access import DocumentsRepository, PostgresPool

from stocksense_news_scout.rss import fetch_rss, parse_rss
from stocksense_news_scout.scout import ScoutResult, store_items


async def known_symbols(pool: PostgresPool) -> list[str]:
    async with pool.connection() as conn:
        rows = await conn.fetch("SELECT DISTINCT symbol FROM market.bars_1d ORDER BY symbol")
    return [str(row["symbol"]) for row in rows]


async def run_once(settings: Settings, pool: PostgresPool) -> ScoutResult:
    if not settings.news_scout_feed_url:
        print("NEWS_SCOUT_FEED_URL is not set; nothing to poll (see .env.example)")
        return ScoutResult(fetched=0, stored=0, duplicates=0)

    symbols = await known_symbols(pool)
    repo = DocumentsRepository(pool)
    clock = LiveClock()
    async with httpx.AsyncClient() as client:
        xml_text = await fetch_rss(settings.news_scout_feed_url, client=client)
    items = parse_rss(xml_text)
    return await store_items(
        items,
        repo=repo,
        source_name=settings.news_scout_source_name,
        known_symbols=symbols,
        clock=clock,
    )


async def main() -> int:
    settings = Settings()
    pool = PostgresPool(settings.postgres_dsn)
    await pool.open()
    try:
        result = await run_once(settings, pool)
    finally:
        await pool.close()
    print(f"fetched {result.fetched}, stored {result.stored}, duplicates {result.duplicates}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
