import asyncio
import uuid
from datetime import UTC, datetime
from typing import Any

from stocksense_auditor.reconciliation import reconcile_positions
from stocksense_tenancy import TenantContext

NOW = datetime(2026, 10, 7, 12, tzinfo=UTC)
CTX = TenantContext.for_system(uuid.UUID("11111111-1111-1111-1111-111111111111"))


class _Store:
    def __init__(self, fills: list[dict[str, Any]], positions: list[dict[str, Any]]) -> None:
        self._fills = fills
        self._positions = positions
        self.recorded: list[tuple[str, list[dict[str, Any]]]] = []
        self.killswitch: dict[str, Any] | None = None

    async def fills_with_sides(self, ctx: TenantContext) -> list[dict[str, Any]]:
        return self._fills

    async def positions(self, ctx: TenantContext) -> list[dict[str, Any]]:
        return self._positions

    async def record_reconciliation(
        self, ctx: TenantContext, run_id: str, at: datetime, mismatches: list[dict[str, Any]]
    ) -> None:
        self.recorded.append((run_id, mismatches))

    async def set_killswitch(
        self, ctx: TenantContext, *, active: bool, reason: str, by: str, at: datetime
    ) -> None:
        self.killswitch = {"active": active, "reason": reason, "by": by}


def _fill(side: str, quantity: int, price: float) -> dict[str, Any]:
    return {
        "symbol": "INFY",
        "side": side,
        "quantity": quantity,
        "price": price,
        "fill_id": "x",
        "known_time": NOW,
    }


def test_matching_positions_reconcile_cleanly_and_leave_trading_on() -> None:
    store = _Store(
        [_fill("buy", 10, 100.0), _fill("buy", 5, 110.0)], [{"symbol": "INFY", "quantity": 15}]
    )
    mismatches = asyncio.run(reconcile_positions(store, CTX, NOW))
    assert mismatches == []
    assert store.killswitch is None
    assert store.recorded[0][1] == []


def test_an_injected_position_mismatch_is_recorded_and_pauses_trading() -> None:
    store = _Store([_fill("buy", 10, 100.0)], [{"symbol": "INFY", "quantity": 12}])
    mismatches = asyncio.run(reconcile_positions(store, CTX, NOW))
    assert [m.kind for m in mismatches] == ["position"]
    assert store.killswitch is not None and store.killswitch["active"] is True
    assert store.killswitch["by"] == "system"
    assert "trading paused" in store.killswitch["reason"]
    assert store.recorded[0][1][0]["key"] == "INFY"


def test_a_position_with_no_fills_behind_it_is_a_mismatch() -> None:
    store = _Store([], [{"symbol": "TCS", "quantity": 4}])
    mismatches = asyncio.run(reconcile_positions(store, CTX, NOW))
    assert len(mismatches) == 1 and mismatches[0].key == "TCS"


def test_the_daily_loss_monitor_switches_the_kill_switch_on() -> None:
    """A breach of the daily-loss limit must stop trading before any proposal is made."""
    from types import SimpleNamespace

    from stocksense_auditor.trading_job import propose_trades

    class _Repo:
        def __init__(self) -> None:
            self.switched: dict[str, Any] | None = None

        async def get_policy(self, ctx: TenantContext) -> dict[str, Any]:
            return {"trading_enabled": True, "limits": {}}

        async def positions(self, ctx: TenantContext) -> list[dict[str, Any]]:
            return [
                {
                    "symbol": "INFY",
                    "quantity": 10,
                    "average_cost": 2000.0,
                    "realised_pnl": -30_000.0,
                }
            ]

        async def market_snapshot(self, symbol: str) -> Any:
            return SimpleNamespace(last_close=1900.0, previous_close=1900.0, average_volume_20d=1e6)

        async def killswitch(self, ctx: TenantContext) -> dict[str, Any]:
            return {"active": False}

        async def set_killswitch(
            self, ctx: TenantContext, *, active: bool, reason: str, by: str, at: datetime
        ) -> None:
            self.switched = {"active": active, "by": by, "reason": reason}

    repo = _Repo()
    created = asyncio.run(propose_trades(None, CTX, NOW, trading_repo=repo))  # type: ignore[arg-type]
    assert created == []
    assert repo.switched is not None and repo.switched["active"] is True
    assert repo.switched["by"] == "system"
