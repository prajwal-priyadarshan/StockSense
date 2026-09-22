from __future__ import annotations

from sqlalchemy.orm import Session

from models import Stock

# Mirrors frontend/src/data/tickers.js so the seeded universe matches what the
# UI lets a user search/select.
STOCK_SEED: list[dict] = [
    {"ticker": "TCS.NS", "name": "Tata Consultancy Services", "exchange": "NSE", "sector": "IT"},
    {"ticker": "RELIANCE.NS", "name": "Reliance Industries", "exchange": "NSE", "sector": "Energy"},
    {"ticker": "HDFCBANK.NS", "name": "HDFC Bank", "exchange": "NSE", "sector": "Banking"},
    {"ticker": "INFY.NS", "name": "Infosys", "exchange": "NSE", "sector": "IT"},
    {"ticker": "ICICIBANK.NS", "name": "ICICI Bank", "exchange": "NSE", "sector": "Banking"},
    {"ticker": "LT.NS", "name": "Larsen & Toubro", "exchange": "NSE", "sector": "Industrials"},
    {"ticker": "SBIN.NS", "name": "State Bank of India", "exchange": "NSE", "sector": "Banking"},
    {"ticker": "ITC.NS", "name": "ITC", "exchange": "NSE", "sector": "FMCG"},
    {"ticker": "AXISBANK.NS", "name": "Axis Bank", "exchange": "NSE", "sector": "Banking"},
    {"ticker": "SUNPHARMA.NS", "name": "Sun Pharma", "exchange": "NSE", "sector": "Healthcare"},
    {"ticker": "ADANIENT.NS", "name": "Adani Enterprises", "exchange": "NSE", "sector": "Industrials"},
    {"ticker": "BHARTIARTL.NS", "name": "Bharti Airtel", "exchange": "NSE", "sector": "Telecom"},
]


def seed_stocks(db: Session) -> None:
    """Idempotently make sure the configured stock universe exists in the DB.

    Without this the `stocks` table stays empty forever (nothing else ever
    inserts into it), so the nightly pipeline and every stock-listing
    endpoint silently return nothing.
    """
    existing_tickers = {ticker for (ticker,) in db.query(Stock.ticker).all()}
    created = False
    for row in STOCK_SEED:
        if row["ticker"] in existing_tickers:
            continue
        db.add(Stock(**row))
        created = True
    if created:
        db.commit()
