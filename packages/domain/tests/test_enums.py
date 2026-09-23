from stocksense_domain import Horizon, MarketSessionState, Scenario


def test_horizon_values() -> None:
    assert {h.value for h in Horizon} == {"intraday", "1d", "5d", "20d"}


def test_scenario_values() -> None:
    assert {s.value for s in Scenario} == {"rerate", "range", "derate"}


def test_market_session_state_values() -> None:
    assert {s.value for s in MarketSessionState} == {
        "closed",
        "pre_open",
        "normal",
        "closing",
        "post_close",
    }
