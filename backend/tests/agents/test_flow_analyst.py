from datetime import date, timedelta

from stocksense_agents.analysts.flow import FlowAnalyst
from stocksense_agents.base import (
    AnalysisContext,
    DailySeries,
    Deal,
    FlowData,
    InstitutionalFlow,
    MarketView,
)

DAYS = tuple(date(2026, 11, 1) + timedelta(days=i) for i in range(33))
TODAY = DAYS[-1]


def _deal(day: date, side: str, quantity: float, client: str = "A FUND") -> Deal:
    return Deal("INFY", day, "bulk", client, side, quantity, 1500.0)


def _analyse(flows: FlowData | None):  # type: ignore[no-untyped-def]
    flat = (1.0,) * len(DAYS)
    series = DailySeries(DAYS, flat, flat, (1_000_000.0,) * len(DAYS))
    market = MarketView({"INFY": dict.fromkeys(DAYS, 1.0)})
    return FlowAnalyst().analyse(AnalysisContext("INFY", TODAY, series, market, flows=flows))


def _flows(*deals: Deal, through: date | None = TODAY, money=()) -> FlowData:  # type: ignore[no-untyped-def]
    return FlowData(deals, tuple(money), through)


def test_net_buying_in_deals_is_evidence_sized_against_usual_volume() -> None:
    report = _analyse(_flows(_deal(TODAY, "buy", 80_000), _deal(TODAY, "sell", 10_000, "B")))
    (item,) = report.evidence
    assert item.evidence_key == "flow.deals.buying:strong" and report.stance == "positive"
    assert "70,000" in item.sources[0].value and "A FUND" in item.sources[0].value


def test_a_block_that_changes_hands_has_a_buyer_and_a_seller_and_no_lean() -> None:
    report = _analyse(_flows(_deal(TODAY, "buy", 90_000), _deal(TODAY, "sell", 90_000, "B")))
    assert report.status == "ok" and report.evidence == ()


def test_deals_after_the_day_or_long_before_it_are_not_seen() -> None:
    report = _analyse(
        _flows(_deal(DAYS[2], "sell", 90_000), _deal(TODAY + timedelta(1), "buy", 90_000))
    )
    assert report.evidence == () and "No notable" in report.summary


def test_institutional_money_is_reported_as_market_context_only() -> None:
    money = [InstitutionalFlow(d, "fii", -500.0) for d in DAYS[-5:]]
    report = _analyse(_flows(money=money))
    assert report.metrics["fii_net_5d"] == -2500.0 and report.evidence == ()
    assert "Foreign institutions sold" in report.summary


def test_quiet_is_claimed_only_as_far_back_as_the_files_go() -> None:
    report = _analyse(FlowData((), (), TODAY, DAYS[-3]))
    assert f"since {DAYS[-3].isoformat()}" in report.summary


def test_a_quiet_stock_is_only_reported_when_the_files_cover_the_day() -> None:
    assert _analyse(None).status == "no_data"
    assert _analyse(_flows(through=None)).status == "no_data"
    stale = _analyse(_flows(through=TODAY - timedelta(days=12)))
    assert stale.status == "no_data" and "imported only up to" in stale.summary
