from __future__ import annotations

import logging
from dataclasses import dataclass

from data.ticker_registry import load_expanded_universe
from database import SessionLocal

logger = logging.getLogger(__name__)


@dataclass
class UniverseIngestReport:
    new_tickers: int = 0


def ingest_expanded_universe() -> UniverseIngestReport:
    """Load the Nifty 500 list into `stocks`/`ticker_aliases` (ENHANCEMENT_PLAN.md
    §5.1). Changes rarely - run daily, not on every app boot, since it's a
    network fetch and every other data/*.py fetcher in this codebase is
    best-effort (never raises into the caller).
    """
    db = SessionLocal()
    try:
        new_tickers = load_expanded_universe(db)
    finally:
        db.close()
    return UniverseIngestReport(new_tickers=new_tickers)
