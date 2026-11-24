"""Connecting the broker feed at startup survives a broker outage and retries with a back-off."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from stocksense_tick_ingest import main as main_module
from stocksense_tick_ingest.feed_retry import connect_with_retry
from stocksense_tick_ingest.main import AppState

FEED = object()


class _Script:
    """A `build` that raises for the first `failures` calls, then returns `result`."""

    def __init__(self, failures: int, result: Any = FEED) -> None:
        self.calls = 0
        self._failures = failures
        self._result = result

    async def __call__(self) -> Any:
        self.calls += 1
        if self.calls <= self._failures:
            raise ConnectionError("Connection reset by peer")
        return self._result


def _run(build: _Script, **kwargs: Any) -> tuple[Any, list[float]]:
    delays: list[float] = []

    async def sleep(seconds: float) -> None:
        delays.append(seconds)

    result = asyncio.run(connect_with_retry(build, sleep=sleep, **kwargs))
    return result, delays


def test_a_feed_that_connects_first_time_is_returned_without_waiting() -> None:
    result, delays = _run(_Script(failures=0))
    assert result is FEED
    assert delays == []


def test_it_retries_with_a_doubling_back_off_until_the_broker_answers() -> None:
    build = _Script(failures=3)
    result, delays = _run(build, initial=30.0, factor=2.0, maximum=900.0)
    assert result is FEED
    assert build.calls == 4
    assert delays == [30.0, 60.0, 120.0]


def test_the_back_off_stops_growing_at_the_maximum() -> None:
    _, delays = _run(_Script(failures=5), initial=30.0, factor=2.0, maximum=100.0)
    assert delays == [30.0, 60.0, 100.0, 100.0, 100.0]


def test_it_gives_up_when_the_credentials_are_missing_or_rejected() -> None:
    # build_feed returns None for that case: retrying cannot fix a configuration problem.
    build = _Script(failures=0, result=None)
    result, delays = _run(build)
    assert result is None
    assert build.calls == 1
    assert delays == []


def test_a_retry_after_a_failed_first_attempt_waits_before_trying_again() -> None:
    # The startup attempt has just failed; trying again at once would double the login rate.
    build = _Script(failures=0)
    result, delays = _run(build, initial=30.0, wait_first=True)
    assert result is FEED
    assert delays == [30.0]
    assert build.calls == 1


def test_each_failure_is_reported_with_the_wait_before_the_next_try() -> None:
    seen: list[tuple[str, float]] = []
    _run(
        _Script(failures=2),
        initial=30.0,
        on_failure=lambda exc, delay: seen.append((type(exc).__name__, delay)),
    )
    assert seen == [("ConnectionError", 30.0), ("ConnectionError", 60.0)]


class _Producer:
    async def start(self) -> None: ...

    async def stop(self) -> None: ...


class _Redis:
    async def hset(self, key: str, mapping: dict[str, str]) -> None: ...


class _Clock:
    def now(self) -> Any:
        from datetime import UTC, datetime

        return datetime(2026, 11, 24, 10, 0, tzinfo=UTC)


def test_start_survives_a_failed_broker_login_and_reports_the_feed_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def failing_build_feed(settings: Any, clock: Any) -> Any:
        raise ConnectionError("Connection reset by peer")

    monkeypatch.setattr(main_module, "build_feed", failing_build_feed)
    monkeypatch.setattr(main_module, "configure_logging", lambda *a, **k: None)
    monkeypatch.setattr(main_module, "configure_tracing", lambda *a, **k: None)

    state = AppState.__new__(AppState)
    state.settings = type(
        "S",
        (),
        {
            "stocksense_env": type("E", (), {"value": "local"})(),
            "otel_exporter_otlp_traces_endpoint": None,
        },
    )()  # type: ignore[assignment]
    state.clock = _Clock()  # type: ignore[assignment]
    state.producer = _Producer()  # type: ignore[assignment]
    state.redis = _Redis()  # type: ignore[assignment]
    state._tasks = []
    state._connection = None
    state._handler = None
    state._instrument_to_symbol = {}
    state._startup_feed_status = "down"

    async def scenario() -> None:
        await state.start()  # must not raise
        assert state._connection is None
        assert state._current_feed_status() == "down"
        assert len(state._tasks) == 2  # the status reporter and the background reconnect
        for task in state._tasks:
            task.cancel()

    asyncio.run(scenario())
