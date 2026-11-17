from stocksense_push.sessions import SessionRegistry


def test_create_and_get_session() -> None:
    registry = SessionRegistry()
    registry.create("s1")
    assert registry.get("s1") is not None
    assert registry.get("missing") is None


def test_subscribe_and_unsubscribe() -> None:
    registry = SessionRegistry()
    registry.create("s1")
    registry.subscribe("s1", ["live:INFY", "live:TCS"])
    assert registry.get("s1").channels == {"live:INFY", "live:TCS"}  # type: ignore[union-attr]

    registry.unsubscribe("s1", ["live:INFY"])
    assert registry.get("s1").channels == {"live:TCS"}  # type: ignore[union-attr]


def test_remove_session() -> None:
    registry = SessionRegistry()
    registry.create("s1")
    registry.remove("s1")
    assert registry.get("s1") is None


def test_next_seq_is_monotonic() -> None:
    registry = SessionRegistry()
    session = registry.create("s1")
    assert session.next_seq() == 1
    assert session.next_seq() == 2
    assert session.next_seq() == 3


def test_sessions_subscribed_to_exact_channel() -> None:
    registry = SessionRegistry()
    registry.create("s1")
    registry.subscribe("s1", ["live:INFY"])
    registry.create("s2")
    registry.subscribe("s2", ["live:TCS"])

    subscribed = registry.sessions_subscribed_to("live:INFY")
    assert [s.session_id for s in subscribed] == ["s1"]


def test_sessions_subscribed_to_wildcard_channel() -> None:
    registry = SessionRegistry()
    registry.create("s1")
    registry.subscribe("s1", ["screener:*"])

    subscribed = registry.sessions_subscribed_to("screener:belief_shift_15m")
    assert [s.session_id for s in subscribed] == ["s1"]


def test_no_sessions_subscribed_returns_empty() -> None:
    registry = SessionRegistry()
    registry.create("s1")
    assert registry.sessions_subscribed_to("live:INFY") == []
