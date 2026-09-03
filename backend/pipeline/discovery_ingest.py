from __future__ import annotations

import logging
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from data import discovery_scraper
from data.nse_client import NSEFetchError
from database import SessionLocal
from models import DiscoverySignal, Stock

logger = logging.getLogger(__name__)


@dataclass
class DiscoveryIngestReport:
    fetched: int = 0
    new_tickers: list[str] = field(default_factory=list)
    error: str | None = None


def _ensure_stock(db: Session, symbol: str) -> str | None:
    """Insert `symbol` into `stocks` (inactive) if it's not tracked yet.

    Same on-ramp §5.1's full exchange-list load will use: any ticker that
    shows up on a gainers/losers/52-week list becomes linkable and, once
    promoted `is_active=True`, scoreable - without a code change.
    """
    ticker = f"{symbol}.NS"
    exists = db.query(Stock.id).filter(Stock.ticker == ticker).first()
    if exists:
        return None
    db.add(Stock(ticker=ticker, name=symbol, exchange="NSE", is_active=False))
    return ticker


def ingest_discovery_signals() -> DiscoveryIngestReport:
    """Scrape NSE's gainers/losers/most-active/52-week lists (ENHANCEMENT_PLAN.md
    §4.8). No LLM involved - purely a scrape + upsert, free to run often.
    """
    report = DiscoveryIngestReport()
    db = SessionLocal()
    try:
        try:
            rows = discovery_scraper.fetch_nse_top_movers()
        except NSEFetchError as exc:
            logger.warning("discovery_ingest: NSE scrape failed: %s", exc)
            report.error = str(exc)
            rows = []

        for row in rows:
            db.add(
                DiscoverySignal(
                    symbol=row.symbol,
                    source_key=row.source_key,
                    signal_type=row.signal_type,
                    rank=row.rank,
                    value=row.value,
                )
            )
            new_ticker = _ensure_stock(db, row.symbol)
            if new_ticker:
                report.new_tickers.append(new_ticker)

        report.fetched = len(rows)
        db.commit()
    finally:
        db.close()

    if report.fetched or report.new_tickers:
        logger.info(
            "discovery_ingest: %d signals, %d new ticker(s) on-ramped: %s",
            report.fetched, len(report.new_tickers), report.new_tickers,
        )
    return report
