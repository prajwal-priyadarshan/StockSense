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


# --- many workspaces: reference counts and the one-subscription-per-symbol invariant (C-12 to C-15)

import uuid  # noqa: E402

from hypothesis import given  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

SYMBOLS = ["INFY", "TCS", "SBIN", "ITC", "LT", "WIPRO"]


@given(
    st.dictionaries(
        st.integers(1, 5).map(lambda n: uuid.UUID(int=n)),
        st.frozensets(st.sampled_from(SYMBOLS)),
        max_size=5,
    ),
    st.frozensets(st.sampled_from(SYMBOLS)),
)
def test_the_broker_is_subscribed_to_distinct_symbols_never_to_workspace_symbol_pairs(
    by_tenant: dict[uuid.UUID, frozenset[str]], universe: frozenset[str]
) -> None:
    manager = SubscriptionManager()
    manager.set_universe(universe)
    manager.set_all_watchlists(by_tenant)
    manager.apply(manager.diff())

    wanted = set(universe).union(*by_tenant.values()) if by_tenant else set(universe)
    assert manager.desired == frozenset(wanted)
    assert manager.diff().is_empty  # nothing left to do once applied
    # However many workspaces want a symbol, it is one subscription.
    counts = manager.reference_counts()
    assert sum(counts.values()) == sum(len(s) for s in by_tenant.values())
    assert set(counts) | set(universe) == wanted


def test_a_symbol_is_dropped_only_when_the_last_workspace_leaves_and_the_universe_is_a_floor() -> (
    None
):
    a, b = uuid.UUID(int=1), uuid.UUID(int=2)
    manager = SubscriptionManager()
    manager.set_universe(frozenset({"INFY"}))
    manager.set_all_watchlists({a: frozenset({"TCS", "INFY"}), b: frozenset({"TCS"})})
    manager.apply(manager.diff())
    assert manager.reference_counts()["TCS"] == 2

    manager.forget_tenant(a)  # a is suspended
    diff = manager.diff()
    assert diff.to_remove == frozenset()  # b still wants TCS and the universe still wants INFY

    manager.forget_tenant(b)
    diff = manager.diff()
    assert diff.to_remove == frozenset({"TCS"}) and manager.desired == frozenset({"INFY"})
    manager.apply(diff)
    assert manager.desired == frozenset({"INFY"})  # the floor stays with no workspace online


def test_rebuilding_from_the_same_sources_twice_never_double_counts() -> None:
    a = uuid.UUID(int=1)
    manager = SubscriptionManager()
    for _ in range(3):
        manager.set_all_watchlists({a: frozenset({"TCS"})})
    assert manager.reference_counts()["TCS"] == 1
