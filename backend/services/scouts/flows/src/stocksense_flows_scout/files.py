"""The exchange's bulk deal, block deal and FII/DII downloads, saved by hand as CSV.

A deals file says what happened only for the period it was downloaded for, so that period is
recorded with it: a day outside every imported period is unknown, not quiet. Unless stated, the
period is the first to the last date in the file."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date

from stocksense_data_access.flows_repo import StoredDeal, StoredInstitutional
from stocksense_documents.tables import BadFile, parse_date, parse_number, read_rows

DEAL_COLUMNS = {
    "date": ("date", "dealdate", "tradedate"),
    "symbol": ("symbol",),
    "client": ("clientname", "client"),
    "side": ("buysell", "dealtype"),
    "quantity": ("quantity",),
    "price": ("tradeprice", "price"),
}
MONEY_COLUMNS = {
    "category": ("category",),
    "date": ("date",),
    "net": ("netvalue", "net"),
}


@dataclass(frozen=True)
class DealFile:
    deals: tuple[StoredDeal, ...]
    from_date: date
    through_date: date


def _past(value: str, today: date) -> date:
    day = parse_date(value)
    if day > today:
        raise ValueError(f"{day.isoformat()} is in the future")
    return day


def parse_deals(
    text: str,
    kind: str,
    symbols: Collection[str],
    today: date,
    *,
    from_date: date | None = None,
    through_date: date | None = None,
) -> DealFile:
    deals, days = [], []
    for number, row in read_rows(text, DEAL_COLUMNS):
        try:
            day = _past(row["date"], today)
            side = row["side"].lower()
            if side not in ("buy", "sell"):
                raise ValueError(f"the side must be buy or sell, not {row['side']!r}")
            quantity, price = parse_number(row["quantity"]), parse_number(row["price"])
            if not quantity or not price or quantity < 0 or price < 0:
                raise ValueError("quantity and price must be positive")
        except ValueError as error:
            raise BadFile(f"line {number}: {error}") from None
        days.append(day)
        symbol = row["symbol"].upper()
        if symbol in symbols:
            deals.append(StoredDeal(symbol, day, kind, row["client"], side, quantity, price))
    if not days and (from_date is None or through_date is None):
        raise BadFile("the file lists no deals: say which period it covers with --from and --to")
    start = from_date or min(days)
    end = through_date or max(days)
    if start > end or end > today or any(not start <= d <= end for d in days):
        raise BadFile("the file has dates outside the stated period, or the period is impossible")
    return DealFile(tuple(deals), start, end)


def parse_institutional(text: str, today: date) -> list[StoredInstitutional]:
    figures = []
    for number, row in read_rows(text, MONEY_COLUMNS):
        try:
            name = row["category"].lower()
            category = "fii" if "fii" in name or "fpi" in name else "dii" if "dii" in name else None
            if category is None:
                raise ValueError(f"category must be FII or DII, not {row['category']!r}")
            net = parse_number(row["net"])
            if net is None:
                raise ValueError("no net value")
            figures.append(StoredInstitutional(_past(row["date"], today), category, net))
        except ValueError as error:
            raise BadFile(f"line {number}: {error}") from None
    return figures
