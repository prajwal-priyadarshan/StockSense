from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session

from data import nse_client
from data.nse_client import NSEFetchError
from models import Stock, TickerAlias

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AliasSeed:
    ticker: str
    alias: str
    alias_type: str  # "legal_name" | "common" | "brand" | "ticker" | "abbrev"
    is_ambiguous: bool = False


# Seeded from pipeline/seed.py's 12-name universe (ENHANCEMENT_PLAN.md §5.1),
# plus the common/brand/abbreviation variants a news headline actually uses.
# `is_ambiguous=True` marks a name that collides with another company or a
# generic word/acronym - it always escalates to tier-3 LLM disambiguation
# (§5.2) rather than being trusted on an exact or fuzzy match alone.
ALIAS_SEED: list[AliasSeed] = [
    # TCS.NS - Tata Consultancy Services
    AliasSeed("TCS.NS", "Tata Consultancy Services", "legal_name"),
    AliasSeed("TCS.NS", "Tata Consultancy Services Ltd", "legal_name"),
    AliasSeed("TCS.NS", "TCS", "abbrev"),
    AliasSeed("TCS.NS", "Tata Consultancy", "common"),

    # RELIANCE.NS - Reliance Industries. "Reliance" alone also names Reliance
    # Power and Reliance Infrastructure (unrelated listed companies) -
    # ambiguous.
    AliasSeed("RELIANCE.NS", "Reliance Industries", "legal_name"),
    AliasSeed("RELIANCE.NS", "Reliance Industries Ltd", "legal_name"),
    AliasSeed("RELIANCE.NS", "RIL", "abbrev"),
    AliasSeed("RELIANCE.NS", "Reliance", "common", is_ambiguous=True),

    # HDFCBANK.NS - HDFC Bank. "HDFC" alone is ambiguous post the 2023 HDFC
    # Ltd merger (HDFC Life, HDFC AMC still trade separately under the name).
    AliasSeed("HDFCBANK.NS", "HDFC Bank", "legal_name"),
    AliasSeed("HDFCBANK.NS", "HDFC Bank Ltd", "legal_name"),
    AliasSeed("HDFCBANK.NS", "HDFCB", "abbrev"),
    AliasSeed("HDFCBANK.NS", "HDFC", "abbrev", is_ambiguous=True),

    # INFY.NS - Infosys
    AliasSeed("INFY.NS", "Infosys", "legal_name"),
    AliasSeed("INFY.NS", "Infosys Ltd", "legal_name"),
    AliasSeed("INFY.NS", "Infosys Limited", "legal_name"),

    # ICICIBANK.NS - ICICI Bank. "ICICI" alone is ambiguous (ICICI Prudential,
    # ICICI Lombard also trade separately).
    AliasSeed("ICICIBANK.NS", "ICICI Bank", "legal_name"),
    AliasSeed("ICICIBANK.NS", "ICICI Bank Ltd", "legal_name"),
    AliasSeed("ICICIBANK.NS", "ICICI", "abbrev", is_ambiguous=True),

    # LT.NS - Larsen & Toubro
    AliasSeed("LT.NS", "Larsen & Toubro", "legal_name"),
    AliasSeed("LT.NS", "Larsen and Toubro", "legal_name"),
    AliasSeed("LT.NS", "L&T", "brand"),
    AliasSeed("LT.NS", "LT", "ticker", is_ambiguous=True),  # 2-letter, collides easily

    # SBIN.NS - State Bank of India. "SBI" alone is ambiguous (SBI Life,
    # SBI Cards, SBI Mutual Fund all trade/operate separately) - §5.2's own
    # example.
    AliasSeed("SBIN.NS", "State Bank of India", "legal_name"),
    AliasSeed("SBIN.NS", "SBI", "abbrev", is_ambiguous=True),

    # ITC.NS - ITC Ltd. §5.2's own example: "ITC" is also a generic acronym
    # (Income Tax Certificate, Institute of Trichology, etc.) in unrelated
    # copy.
    AliasSeed("ITC.NS", "ITC", "common", is_ambiguous=True),
    AliasSeed("ITC.NS", "ITC Ltd", "legal_name"),
    AliasSeed("ITC.NS", "ITC Limited", "legal_name"),

    # AXISBANK.NS - Axis Bank
    AliasSeed("AXISBANK.NS", "Axis Bank", "legal_name"),
    AliasSeed("AXISBANK.NS", "Axis Bank Ltd", "legal_name"),

    # SUNPHARMA.NS - Sun Pharmaceutical Industries
    AliasSeed("SUNPHARMA.NS", "Sun Pharma", "common"),
    AliasSeed("SUNPHARMA.NS", "Sun Pharmaceutical", "legal_name"),
    AliasSeed("SUNPHARMA.NS", "Sun Pharmaceutical Industries", "legal_name"),

    # ADANIENT.NS - Adani Enterprises. "Adani" alone spans the whole Adani
    # group (Adani Ports, Adani Power, Adani Green, ...) - ambiguous.
    AliasSeed("ADANIENT.NS", "Adani Enterprises", "legal_name"),
    AliasSeed("ADANIENT.NS", "Adani Enterprises Ltd", "legal_name"),
    AliasSeed("ADANIENT.NS", "Adani", "common", is_ambiguous=True),

    # BHARTIARTL.NS - Bharti Airtel
    AliasSeed("BHARTIARTL.NS", "Bharti Airtel", "legal_name"),
    AliasSeed("BHARTIARTL.NS", "Airtel", "brand"),
    AliasSeed("BHARTIARTL.NS", "Bharti Airtel Ltd", "legal_name"),
]


def seed_ticker_aliases(db: Session) -> None:
    """Idempotently load ALIAS_SEED. Call alongside pipeline.seed.seed_stocks -
    without this the linker has no aliases to match against for any stock.
    """
    tickers = {row.ticker for row in ALIAS_SEED}
    stock_ids = {
        ticker: stock_id
        for ticker, stock_id in db.query(Stock.ticker, Stock.id).filter(Stock.ticker.in_(tickers)).all()
    }
    existing = {
        (stock_id, alias)
        for stock_id, alias in db.query(TickerAlias.stock_id, TickerAlias.alias).all()
    }

    created = False
    for row in ALIAS_SEED:
        stock_id = stock_ids.get(row.ticker)
        if stock_id is None:
            logger.warning("ticker_registry: seed alias for unknown ticker %s, skipping", row.ticker)
            continue
        if (stock_id, row.alias) in existing:
            continue
        db.add(
            TickerAlias(
                stock_id=stock_id,
                alias=row.alias,
                alias_type=row.alias_type,
                is_ambiguous=row.is_ambiguous,
            )
        )
        created = True

    if created:
        db.commit()


def _company_alias_from_name(name: str) -> str:
    """Strip the trailing "Ltd."/"Limited" boilerplate so the CSV's legal name
    also works as a plain-prose alias (news rarely says "ABB India Ltd.").
    """
    stripped = name
    for suffix in (" Ltd.", " Ltd", " Limited"):
        if stripped.endswith(suffix):
            stripped = stripped[: -len(suffix)]
            break
    return stripped.strip()


def load_expanded_universe(db: Session) -> int:
    """Load the Nifty 500 constituent list into `stocks` (is_active=False) and
    seed one alias per row (ENHANCEMENT_PLAN.md §5.1's "full exchange list").

    Best-effort: an unreachable/blocked source logs and returns 0 rather than
    raising, matching every other data/*.py fetcher in this codebase.
    """
    try:
        rows = nse_client.fetch_nifty500_list()
    except NSEFetchError as exc:
        logger.warning("ticker_registry: could not load expanded universe: %s", exc)
        return 0

    existing_tickers = {t for (t,) in db.query(Stock.ticker).all()}
    stock_by_ticker: dict[str, Stock] = {}
    added = 0

    for row in rows:
        symbol = row.get("symbol")
        if not symbol:
            continue
        ticker = f"{symbol}.NS"
        if ticker not in existing_tickers:
            stock = Stock(
                ticker=ticker,
                name=row.get("company_name") or symbol,
                exchange="NSE",
                sector=row.get("sector"),
                is_active=False,
            )
            db.add(stock)
            db.flush()
            existing_tickers.add(ticker)
            stock_by_ticker[ticker] = stock
            added += 1
        else:
            stock = stock_by_ticker.get(ticker)
            if stock is None:
                stock = db.query(Stock).filter(Stock.ticker == ticker).first()
                stock_by_ticker[ticker] = stock

        company_name = row.get("company_name")
        if stock is not None and company_name:
            alias_text = _company_alias_from_name(company_name)
            exists = (
                db.query(TickerAlias.id)
                .filter(TickerAlias.stock_id == stock.id, TickerAlias.alias == alias_text)
                .first()
            )
            if not exists:
                db.add(TickerAlias(stock_id=stock.id, alias=alias_text, alias_type="legal_name"))

    db.commit()
    if added:
        logger.info("ticker_registry: on-ramped %d new ticker(s) from the Nifty 500 list", added)
    return added
