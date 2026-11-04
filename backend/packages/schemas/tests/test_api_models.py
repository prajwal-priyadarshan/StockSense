from datetime import UTC, datetime

from stocksense_schemas import (
    BarModel,
    DashboardResponse,
    QuoteModel,
    StockPageResponse,
    SystemStatusResponse,
    WatchlistResponse,
    WatchlistUpdateRequest,
)

NOW = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


def test_dashboard_response_round_trips() -> None:
    response = DashboardResponse(
        market_status="normal",
        quotes=[QuoteModel(symbol="INFY", ltp=1500.0, change=10.0, change_pct=0.67, volume=1000)],
        seq=1,
    )
    restored = DashboardResponse.model_validate_json(response.model_dump_json())
    assert restored == response


def test_stock_page_response() -> None:
    bar = BarModel(bar_start=NOW, bar_end=NOW, open=1, high=2, low=0.5, close=1.5, volume=100)
    response = StockPageResponse(
        symbol="INFY",
        quote=QuoteModel(symbol="INFY", ltp=1500.0, change=10.0, change_pct=0.67, volume=1000),
        bars_1m=[bar],
    )
    assert response.bars_1m[0].high == 2


def test_watchlist_models() -> None:
    assert WatchlistResponse(symbols=["INFY"]).symbols == ["INFY"]
    assert WatchlistUpdateRequest(symbols=["INFY", "TCS"]).symbols == ["INFY", "TCS"]


def test_system_status_response() -> None:
    status = SystemStatusResponse(
        feed_status="connected", market_session="normal", source_health={"kite": "ok"}
    )
    assert status.source_health["kite"] == "ok"
