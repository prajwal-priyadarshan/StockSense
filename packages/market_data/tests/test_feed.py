import asyncio
import threading
from typing import Any

import pytest
from stocksense_market_data.angelone import AngelOneFeed, AngelOneSession
from stocksense_market_data.angelone.feed import MAX_INSTRUMENTS_PER_CONNECTION


class FakeSocket:
    def __init__(self) -> None:
        self.subscribed: list[tuple[str, int, list[dict[str, Any]]]] = []
        self.unsubscribed: list[tuple[str, int, list[dict[str, Any]]]] = []
        self.closed = False
        self._release = threading.Event()
        self.on_open = self.on_data = self.on_error = self.on_close = None

    def connect(self) -> None:
        self._release.wait(timeout=5)

    def close_connection(self) -> None:
        self.closed = True
        self._release.set()

    def subscribe(self, correlation_id: str, mode: int, token_list: list[dict[str, Any]]) -> None:
        self.subscribed.append((correlation_id, mode, token_list))

    def unsubscribe(self, correlation_id: str, mode: int, token_list: list[dict[str, Any]]) -> None:
        self.unsubscribed.append((correlation_id, mode, token_list))


def _session() -> AngelOneSession:
    return AngelOneSession(
        smart=object(), api_key="k", client_code="A1", auth_token="t", feed_token="f"
    )


def _message(**overrides: Any) -> dict[str, Any]:
    message = {
        "subscription_mode": 2,
        "exchange_type": 1,
        "token": "2885",
        "exchange_timestamp": 1_790_000_000_000,
        "last_traded_price": 291_550,
        "volume_trade_for_the_day": 10,
    }
    message.update(overrides)
    return message


def test_subscriptions_made_before_open_are_sent_on_open() -> None:
    async def run() -> None:
        socket = FakeSocket()
        feed = AngelOneFeed(_session(), websocket_factory=lambda session: socket)
        feed.start()
        feed.subscribe([2885, 1594])
        assert socket.subscribed == []  # socket not open yet

        socket.on_open(None)
        assert feed.status == "connected"
        assert socket.subscribed == [
            ("stocksense", 2, [{"exchangeType": 1, "tokens": ["1594", "2885"]}])
        ]
        feed.stop()
        assert socket.closed
        assert feed.status == "down"

    asyncio.run(run())


def test_subscribe_and_unsubscribe_after_open_are_incremental() -> None:
    async def run() -> None:
        socket = FakeSocket()
        feed = AngelOneFeed(_session(), websocket_factory=lambda session: socket)
        feed.start()
        socket.on_open(None)
        feed.subscribe([2885])
        feed.subscribe([2885, 1594])  # 2885 already subscribed
        feed.unsubscribe([2885, 999])  # 999 never subscribed

        assert [call[2][0]["tokens"] for call in socket.subscribed] == [["2885"], ["1594"]]
        assert [call[2][0]["tokens"] for call in socket.unsubscribed] == [["2885"]]
        feed.stop()

    asyncio.run(run())


def test_data_messages_become_canonical_tick_batches() -> None:
    async def run() -> None:
        socket = FakeSocket()
        feed = AngelOneFeed(_session(), websocket_factory=lambda session: socket)
        feed.start()

        socket.on_data(None, _message(exchange_type=3))  # dropped: not NSE cash
        socket.on_data(None, _message())
        batch = await asyncio.wait_for(anext(feed.ticks()), timeout=2)

        assert len(batch) == 1
        assert batch[0]["instrument_token"] == 2885
        assert batch[0]["last_price"] == pytest.approx(2915.5)
        assert feed.status == "connected"
        feed.stop()

    asyncio.run(run())


def test_error_degrades_and_close_marks_down() -> None:
    async def run() -> None:
        socket = FakeSocket()
        feed = AngelOneFeed(_session(), websocket_factory=lambda session: socket)
        feed.start()
        socket.on_open(None)
        socket.on_error("Reconnect Error", "boom")
        assert feed.status == "degraded"
        socket.on_close(None)
        assert feed.status == "down"
        feed.stop()

    asyncio.run(run())


def test_subscribing_beyond_the_connection_limit_is_rejected() -> None:
    async def run() -> None:
        feed = AngelOneFeed(_session(), websocket_factory=lambda session: FakeSocket())
        feed.start()
        with pytest.raises(ValueError, match="instruments per connection"):
            feed.subscribe(list(range(1, MAX_INSTRUMENTS_PER_CONNECTION + 2)))
        feed.stop()

    asyncio.run(run())


def test_default_socket_close_accepts_websocket_client_arguments() -> None:
    # websocket-client calls on_close(ws, status, reason); the SDK's own handler rejects that.
    from stocksense_market_data.angelone.feed import _default_websocket_factory

    socket = _default_websocket_factory(_session())
    calls: list[Any] = []
    socket.on_close = calls.append

    socket._on_close("ws", 1000, "bye")

    assert calls == ["ws"]
