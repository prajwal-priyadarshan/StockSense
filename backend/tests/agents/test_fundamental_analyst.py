from datetime import date, timedelta

from stocksense_agents.analysts.fundamental import FundamentalAnalyst
from stocksense_agents.base import AnalysisContext, DailySeries, FinancialResult, MarketView

DAYS = tuple(date(2026, 10, 1) + timedelta(days=i) for i in range(64))
TODAY = DAYS[-1]  # 3 December 2026
YEAR_AGO = date(2025, 9, 30)
LATEST = date(2026, 9, 30)


def _result(period_end: date, published: date, **changes: object) -> FinancialResult:
    values: dict[str, object] = {
        "symbol": "INFY",
        "period_end": period_end,
        "basis": "consolidated",
        "published": published,
        "revenue": 1000.0,
        "net_profit": 100.0,
        "operating_profit": None,
        "eps": 10.0,
        "source": "file",
        "url": None,
    }
    values.update(changes)
    return FinancialResult(**values)  # type: ignore[arg-type]


BEFORE = _result(YEAR_AGO, date(2025, 10, 15))


def _analyse(*results: FinancialResult):  # type: ignore[no-untyped-def]
    flat = (1.0,) * len(DAYS)
    market = MarketView({"INFY": dict.fromkeys(DAYS, 1.0)})
    context = AnalysisContext(
        "INFY", TODAY, DailySeries(DAYS, flat, flat, flat), market, results=results
    )
    return FundamentalAnalyst().analyse(context)


def _keys(report) -> set[str]:  # type: ignore[no-untyped-def]
    return {e.evidence_key for e in report.evidence}


def test_growth_is_measured_against_the_same_quarter_a_year_earlier() -> None:
    latest = _result(LATEST, date(2026, 10, 15), revenue=1180.0, net_profit=130.0, eps=13.0)
    report = _analyse(BEFORE, latest)
    assert report.status == "ok" and report.stance == "positive"
    assert _keys(report) == {
        "fundamental.revenue_growth.up:strong",
        "fundamental.profit_growth.up:strong",
        "fundamental.eps_growth.up:strong",
        "fundamental.margin.up:weak",
    }
    assert report.metrics["revenue_growth"] == 0.18
    revenue = next(e for e in report.evidence if "revenue" in e.evidence_key)
    assert revenue.description == "Revenue up 18% on the same quarter a year earlier"
    assert revenue.day == date(2026, 10, 15)
    assert revenue.sources[0].kind == "result" and "1,180" in revenue.sources[0].value


def test_small_changes_are_not_evidence() -> None:
    latest = _result(LATEST, date(2026, 10, 15), revenue=1020.0, net_profit=102.0, eps=10.2)
    report = _analyse(BEFORE, latest)
    assert report.status == "ok" and report.evidence == () and report.stance == "neutral"


def test_a_swing_into_loss_is_said_as_such_not_as_a_percentage() -> None:
    latest = _result(LATEST, date(2026, 10, 15), net_profit=-40.0, eps=-4.0)
    report = _analyse(BEFORE, latest)
    loss = next(e for e in report.evidence if "profit" in e.evidence_key)
    assert loss.evidence_key == "fundamental.profit_growth.down:strong"
    assert loss.description == "Turned to a loss from a profit a year earlier"
    assert "profit_growth" not in report.metrics and "eps_growth" not in report.metrics


def test_earnings_per_share_is_ignored_when_the_share_count_evidently_changed() -> None:
    latest = _result(LATEST, date(2026, 10, 15), net_profit=130.0, eps=6.5)  # a 1:1 bonus
    report = _analyse(BEFORE, latest)
    assert not any("eps" in key for key in _keys(report))


def test_results_are_unknown_until_published_and_a_restatement_replaces_the_original() -> None:
    first = _result(LATEST, date(2026, 10, 15), revenue=1180.0)
    restated = _result(LATEST, date(2026, 11, 20), revenue=1000.0)
    future = _result(LATEST, TODAY + timedelta(days=1), revenue=5000.0)
    assert _analyse(BEFORE, first, restated, future).metrics["revenue_growth"] == 0.0


def test_consolidated_figures_are_never_compared_with_standalone_ones() -> None:
    latest = _result(LATEST, date(2026, 10, 15), basis="standalone")
    report = _analyse(BEFORE, latest)
    assert report.status == "no_data" and "a year earlier" in report.summary


def test_no_results_or_only_old_ones_is_no_view() -> None:
    assert _analyse().status == "no_data"
    old = _analyse(
        _result(date(2025, 3, 31), date(2025, 4, 15)),
        _result(date(2026, 3, 31), date(2026, 4, 15)),
    )
    assert old.status == "no_data" and "2026-04-15" in old.summary
