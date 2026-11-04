import asyncio

from stocksense_tick_ingest.connection_manager import ConnectionManager

# These exercise ConnectionManager's callback-bridging logic directly - the same private methods
# the real KiteTicker invokes - without ever calling `.connect()` (no network activity).


def test_initial_status_is_down() -> None:
    manager = ConnectionManager("fake-key", "fake-token")
    assert manager.status == "down"


def test_on_connect_sets_status_connected() -> None:
    manager = ConnectionManager("fake-key", "fake-token")
    manager._on_connect(None, None)  # noqa: SLF001
    assert manager.status == "connected"


def test_on_close_sets_status_down() -> None:
    manager = ConnectionManager("fake-key", "fake-token")
    manager._on_connect(None, None)  # noqa: SLF001
    manager._on_close(None, 1000, "bye")  # noqa: SLF001
    assert manager.status == "down"


def test_on_reconnect_sets_status_degraded() -> None:
    manager = ConnectionManager("fake-key", "fake-token")
    manager._on_reconnect(None, 1)  # noqa: SLF001
    assert manager.status == "degraded"


def test_on_noreconnect_sets_status_down() -> None:
    manager = ConnectionManager("fake-key", "fake-token")
    manager._on_connect(None, None)  # noqa: SLF001
    manager._on_noreconnect(None)  # noqa: SLF001
    assert manager.status == "down"


def test_ticks_bridges_callback_into_async_queue() -> None:
    async def run() -> None:
        manager = ConnectionManager("fake-key", "fake-token")
        manager._loop = asyncio.get_running_loop()  # noqa: SLF001
        manager._on_ticks(None, [{"instrument_token": 1}])  # noqa: SLF001

        stream = manager.ticks()
        batch = await asyncio.wait_for(stream.__anext__(), timeout=1)
        assert batch == [{"instrument_token": 1}]

    asyncio.run(run())
