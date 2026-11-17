import asyncio

from stocksense_observability.health import run_checks


def test_run_checks_all_ok() -> None:
    async def ok() -> None:
        return None

    status = asyncio.run(run_checks({"db": ok, "redis": ok}))
    assert status.healthy is True
    assert status.checks == {"db": "ok", "redis": "ok"}


def test_run_checks_reports_failure_and_overall_unhealthy() -> None:
    async def ok() -> None:
        return None

    async def failing() -> None:
        raise RuntimeError("connection refused")

    status = asyncio.run(run_checks({"db": ok, "redis": failing}))
    assert status.healthy is False
    assert status.checks["db"] == "ok"
    assert "connection refused" in status.checks["redis"]


def test_run_checks_with_no_checks_is_healthy() -> None:
    status = asyncio.run(run_checks({}))
    assert status.healthy is True
    assert status.checks == {}
