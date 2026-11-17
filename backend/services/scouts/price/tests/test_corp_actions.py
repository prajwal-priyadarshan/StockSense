import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime

import pytest
from stocksense_price_scout.corp_actions import CorpAction, CorpActionsRepository, adjustment_factor


def test_adjustment_factor_for_a_split() -> None:
    action = CorpAction(
        symbol="INFY", action_type="split", ex_date=date(2026, 1, 1), ratio_from=1, ratio_to=5
    )
    assert adjustment_factor(action) == 0.2


def test_adjustment_factor_for_a_bonus() -> None:
    action = CorpAction(
        symbol="INFY", action_type="bonus", ex_date=date(2026, 1, 1), ratio_from=1, ratio_to=1
    )
    assert adjustment_factor(action) == 1.0


def test_adjustment_factor_for_dividend_is_one() -> None:
    action = CorpAction(
        symbol="INFY", action_type="dividend", ex_date=date(2026, 1, 1), dividend_amount=5.0
    )
    assert adjustment_factor(action) == 1.0


def test_adjustment_factor_requires_ratios_for_split() -> None:
    action = CorpAction(symbol="INFY", action_type="split", ex_date=date(2026, 1, 1))
    with pytest.raises(ValueError, match="require ratio_from"):
        adjustment_factor(action)


def test_adjustment_factor_rejects_non_positive_ratios() -> None:
    action = CorpAction(
        symbol="INFY", action_type="split", ex_date=date(2026, 1, 1), ratio_from=0, ratio_to=5
    )
    with pytest.raises(ValueError, match="must be positive"):
        adjustment_factor(action)


class _FakeConnection:
    def __init__(self) -> None:
        self.executed: list[tuple[str, tuple[object, ...]]] = []

    async def execute(self, query: str, *params: object) -> None:
        self.executed.append((query, params))


class _FakePool:
    def __init__(self, connection: _FakeConnection) -> None:
        self._connection = connection

    @asynccontextmanager
    async def connection(self):  # noqa: ANN201
        yield self._connection


def test_corp_actions_repository_records_a_fact_row() -> None:
    async def run() -> None:
        conn = _FakeConnection()
        repo = CorpActionsRepository(_FakePool(conn))  # type: ignore[arg-type]
        action = CorpAction(
            symbol="INFY", action_type="split", ex_date=date(2026, 1, 1), ratio_from=1, ratio_to=5
        )

        await repo.record(action, known_time=datetime(2026, 1, 2, tzinfo=UTC))

        query, params = conn.executed[0]
        assert "market.corp_actions" in query
        assert "INFY" in params

    asyncio.run(run())
