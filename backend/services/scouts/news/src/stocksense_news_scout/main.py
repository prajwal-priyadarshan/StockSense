"""News Scout entrypoint: one collection pass, a batch job rather than a running service. The daily
workflow runs the same pass; run this to collect between times.

Nothing is fetched unless `NEWS_FEEDS` names feeds whose terms you have checked (see
`docs/DATA-SOURCES.md`).
"""

from __future__ import annotations

import asyncio
import json

from stocksense_clock import LiveClock
from stocksense_config import Settings
from stocksense_data_access import PostgresPool

from stocksense_news_scout.collect import collect_news


async def main() -> int:
    settings = Settings()
    pool = PostgresPool(settings.postgres_dsn)
    await pool.open()
    try:
        result = await collect_news(settings, pool, LiveClock())
    finally:
        await pool.close()
    print(json.dumps(result, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
