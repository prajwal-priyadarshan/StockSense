from datetime import date

import pytest
from stocksense_documents.tables import BadFile
from stocksense_fundamentals_scout.results_file import parse_results

TODAY = date(2026, 12, 4)
HEAD = "symbol,period_end,published,basis,revenue,net_profit,operating_profit,eps,url\n"


def _parse(*lines: str):  # type: ignore[no-untyped-def]
    return parse_results(HEAD + "\n".join(lines), frozenset({"INFY"}), TODAY)


def test_a_quarter_is_read_with_its_publication_date_and_indian_style_numbers() -> None:
    (r,) = _parse('infy,30-Sep-2026,15/10/2026,Consolidated,"44,490",7364,,17.76,')
    assert (r.symbol, r.period_end, r.published) == ("INFY", date(2026, 9, 30), date(2026, 10, 15))
    assert (r.basis, r.revenue, r.net_profit, r.operating_profit, r.eps) == (
        "consolidated", 44490.0, 7364.0, None, 17.76,
    )  # fmt: skip
    assert r.url is None and r.source == "file"


def test_a_loss_may_be_written_in_brackets() -> None:
    (r,) = _parse("INFY,2026-09-30,2026-10-15,standalone,100,(25),,,")
    assert r.net_profit == -25.0


@pytest.mark.parametrize(
    ("line", "why"),
    [
        ("NOPE,2026-09-30,2026-10-15,consolidated,1,1,,,", "not a stock"),
        ("INFY,2026-09-30,2026-09-30,consolidated,1,1,,,", "after the quarter ends"),
        ("INFY,2026-09-30,2026-12-05,consolidated,1,1,,,", "future"),
        ("INFY,2026-09-30,,consolidated,1,1,,,", "not a date"),
        ("INFY,2026-09-30,2026-10-15,group,1,1,,,", "consolidated or standalone"),
        ("INFY,2026-09-30,2026-10-15,consolidated,,,,,", "no figures"),
        ("INFY,2026-09-30,2026-10-15,consolidated,abc,1,,,", "not a number"),
        ("INFY,2026-09-30,2026-10-15,consolidated,1,1,,,ftp://x", "http"),
    ],
)
def test_a_bad_line_rejects_the_file_and_says_which(line: str, why: str) -> None:
    with pytest.raises(BadFile, match=f"line 3: .*{why}"):
        _parse("INFY,2026-06-30,2026-07-15,consolidated,1,1,,,", line)


def test_a_missing_column_is_named() -> None:
    with pytest.raises(BadFile, match="published"):
        parse_results("symbol,period_end,basis,revenue,net_profit\n", frozenset(), TODAY)
