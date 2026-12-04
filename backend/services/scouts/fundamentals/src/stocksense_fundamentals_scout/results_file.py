"""A CSV of quarterly results, one line per quarter, in rupees crore:

symbol, period_end, published, basis, revenue, net_profit, operating_profit, eps, url

`published` is the day the company announced the figures. The last three columns may be left out.
One bad line rejects the whole file, so a file is never half imported."""

from __future__ import annotations

from collections.abc import Collection
from datetime import date

from stocksense_data_access.financials_repo import StoredResult
from stocksense_documents.tables import BadFile, parse_date, parse_number, read_rows

COLUMNS = {
    "symbol": ("symbol",),
    "period_end": ("periodend", "quarterend"),
    "published": ("published", "announced"),
    "basis": ("basis",),
    "revenue": ("revenue",),
    "net_profit": ("netprofit",),
    "operating_profit": ("operatingprofit",),
    "eps": ("eps",),
    "url": ("url", "sourceurl"),
}
OPTIONAL = ("operating_profit", "eps", "url")
BASES = ("consolidated", "standalone")


def _result(row: dict[str, str], symbols: Collection[str], today: date) -> StoredResult:
    symbol = row["symbol"].upper()
    if symbol not in symbols:
        raise ValueError(f"{symbol!r} is not a stock this system follows")
    period_end, published = parse_date(row["period_end"]), parse_date(row["published"])
    if published <= period_end:
        raise ValueError("results are published after the quarter ends, not on or before it")
    if published > today:
        raise ValueError(f"published {published.isoformat()} is in the future")
    basis = row["basis"].lower()
    if basis not in BASES:
        raise ValueError(f"basis must be consolidated or standalone, not {row['basis']!r}")
    revenue, net_profit, operating, eps = (
        parse_number(row.get(name, ""))
        for name in ("revenue", "net_profit", "operating_profit", "eps")
    )
    if revenue is None and net_profit is None:
        raise ValueError("no figures: give revenue or net profit")
    url = row.get("url") or None
    if url and not url.startswith(("https://", "http://")):
        raise ValueError("url must begin with http:// or https://")
    return StoredResult(
        symbol, period_end, basis, published, revenue, net_profit, operating, eps, "file", url
    )


def parse_results(text: str, symbols: Collection[str], today: date) -> list[StoredResult]:
    results = []
    for number, row in read_rows(text, COLUMNS, OPTIONAL):
        try:
            results.append(_result(row, symbols, today))
        except ValueError as error:
            raise BadFile(f"line {number}: {error}") from None
    return results
