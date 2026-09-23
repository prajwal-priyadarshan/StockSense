from stocksense_tick_ingest.subscription_manager import SubscriptionManager


def test_desired_is_union_of_universe_watchlist_and_viewed() -> None:
    manager = SubscriptionManager()
    manager.set_universe(frozenset({"INFY", "TCS"}))
    manager.set_watchlist(frozenset({"TCS", "RELIANCE"}))
    manager.set_viewed("session-1", frozenset({"WIPRO"}))

    assert manager.desired == frozenset({"INFY", "TCS", "RELIANCE", "WIPRO"})


def test_diff_computes_add_and_remove() -> None:
    manager = SubscriptionManager()
    manager.set_universe(frozenset({"INFY", "TCS"}))

    diff = manager.diff()
    assert diff.to_add == frozenset({"INFY", "TCS"})
    assert diff.to_remove == frozenset()
    manager.apply(diff)

    manager.set_universe(frozenset({"TCS", "RELIANCE"}))
    diff2 = manager.diff()
    assert diff2.to_add == frozenset({"RELIANCE"})
    assert diff2.to_remove == frozenset({"INFY"})


def test_apply_updates_subscribed_state() -> None:
    manager = SubscriptionManager()
    manager.set_universe(frozenset({"INFY"}))
    manager.apply(manager.diff())
    assert manager.diff().is_empty


def test_viewed_symbols_from_multiple_sessions_are_unioned() -> None:
    manager = SubscriptionManager()
    manager.set_viewed("s1", frozenset({"INFY"}))
    manager.set_viewed("s2", frozenset({"TCS"}))
    assert manager.desired == frozenset({"INFY", "TCS"})


def test_clearing_a_session_view_removes_its_contribution() -> None:
    manager = SubscriptionManager()
    manager.set_viewed("s1", frozenset({"INFY"}))
    manager.set_viewed("s1", frozenset())
    assert manager.desired == frozenset()


def test_diff_is_empty_property() -> None:
    manager = SubscriptionManager()
    assert manager.diff().is_empty is True
    manager.set_universe(frozenset({"INFY"}))
    assert manager.diff().is_empty is False
