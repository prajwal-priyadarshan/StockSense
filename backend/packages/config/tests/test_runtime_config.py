import asyncio
from datetime import UTC, datetime, timedelta

from stocksense_clock import ReplayClock
from stocksense_config import ConfigVersion, InMemoryRuntimeConfigStore, RuntimeConfig

START = datetime(2026, 9, 23, 4, 0, tzinfo=UTC)


def test_get_returns_default_when_never_set() -> None:
    async def run() -> None:
        store = InMemoryRuntimeConfigStore()
        clock = ReplayClock(START, holidays=frozenset())
        config = RuntimeConfig(store, clock)
        assert await config.get("RISK_MAX_QTY", default=100) == 100

    asyncio.run(run())


def test_set_then_get_returns_latest_value() -> None:
    async def run() -> None:
        store = InMemoryRuntimeConfigStore()
        clock = ReplayClock(START, holidays=frozenset())
        config = RuntimeConfig(store, clock)

        await config.set("RISK_MAX_QTY", 100, actor="operator")
        assert await config.get("RISK_MAX_QTY") == 100

        clock.advance_to(START + timedelta(seconds=10))
        await config.set("RISK_MAX_QTY", 200, actor="operator")
        assert await config.get("RISK_MAX_QTY") == 200

    asyncio.run(run())


def test_get_as_of_clock_time_ignores_future_changes() -> None:
    async def run() -> None:
        store = InMemoryRuntimeConfigStore()
        clock = ReplayClock(START, holidays=frozenset())
        config = RuntimeConfig(store, clock)

        await config.set("RISK_MAX_QTY", 100, actor="operator")
        # Directly record a version "in the future" relative to the clock.
        await store.record(
            ConfigVersion(
                key="RISK_MAX_QTY",
                value=999,
                actor="operator",
                known_time=START + timedelta(hours=1),
            )
        )
        assert await config.get("RISK_MAX_QTY") == 100  # clock hasn't advanced yet

        clock.advance_to(START + timedelta(hours=2))
        assert await config.get("RISK_MAX_QTY") == 999

    asyncio.run(run())


def test_on_change_hook_is_invoked() -> None:
    async def run() -> None:
        store = InMemoryRuntimeConfigStore()
        clock = ReplayClock(START, holidays=frozenset())
        seen: list[ConfigVersion] = []

        async def on_change(version: ConfigVersion) -> None:
            seen.append(version)

        config = RuntimeConfig(store, clock, on_change=on_change)
        await config.set("RISK_MAX_QTY", 100, actor="operator")

        assert len(seen) == 1
        assert seen[0].key == "RISK_MAX_QTY"
        assert seen[0].value == 100

    asyncio.run(run())
