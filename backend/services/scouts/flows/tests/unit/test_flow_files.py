from datetime import date

import pytest
from stocksense_documents.tables import BadFile
from stocksense_flows_scout.files import parse_deals, parse_institutional

TODAY = date(2026, 12, 4)
# The headings of the exchange's download as remembered; check against a real file.
DEALS = (
    '"Date ","Symbol ","Security Name ","Client Name ","Buy / Sell ","Quantity Traded ",'
    '"Trade Price / Wght. Avg. Price ","Remarks "\n'
    '"03-DEC-2026","INFY","Infosys Limited","A FUND","BUY","5,00,000","1,512.40","-"\n'
    '"04-DEC-2026","SMALLCO","Small Co","B","SELL","1000","12","-"\n'
)


def test_a_deals_file_keeps_known_stocks_and_covers_all_its_dates() -> None:
    parsed = parse_deals(DEALS, "bulk", frozenset({"INFY"}), TODAY)
    (deal,) = parsed.deals
    assert (deal.symbol, deal.trade_date, deal.kind, deal.side) == (
        "INFY", date(2026, 12, 3), "bulk", "buy",
    )  # fmt: skip
    assert deal.quantity == 500000.0 and deal.price == 1512.4
    assert (parsed.from_date, parsed.through_date) == (date(2026, 12, 3), date(2026, 12, 4))


def test_the_period_downloaded_may_be_stated_when_it_is_wider_than_the_deals() -> None:
    parsed = parse_deals(
        DEALS, "block", frozenset(), TODAY, from_date=date(2026, 11, 1), through_date=TODAY
    )
    assert parsed.deals == () and parsed.from_date == date(2026, 11, 1)


def test_a_stated_period_must_contain_the_deals() -> None:
    with pytest.raises(BadFile, match="outside"):
        parse_deals(DEALS, "bulk", frozenset(), TODAY, from_date=TODAY, through_date=TODAY)


def test_a_file_with_no_lines_needs_its_period_stated() -> None:
    head = DEALS.splitlines()[0] + "\n"
    with pytest.raises(BadFile, match="--from"):
        parse_deals(head, "bulk", frozenset(), TODAY)


def test_a_bad_side_rejects_the_file() -> None:
    with pytest.raises(BadFile, match="line 2: .*buy or sell"):
        parse_deals(DEALS.replace('"BUY"', '"HOLD"'), "bulk", frozenset({"INFY"}), TODAY)


def test_institutional_figures_are_read_by_category() -> None:
    text = (
        '"CATEGORY","DATE","BUY VALUE","SELL VALUE","NET VALUE"\n'
        '"FII/FPI *","03-Dec-2026","10,000.50","12,000.50","-2,000.00"\n'
        '"DII **","03-Dec-2026","9,000","8,000","1,000"\n'
    )
    fii, dii = parse_institutional(text, TODAY)
    assert (fii.category, fii.net_value, fii.trade_date) == ("fii", -2000.0, date(2026, 12, 3))
    assert (dii.category, dii.net_value) == ("dii", 1000.0)
