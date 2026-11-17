"""The approval-gated trade workflow against a real Temporal server and database (PHASE-07
acceptance: no order is submitted without approval; an unanswered proposal expires and is never
executed; the kill switch cancels an approved order instead of sending it).

Skipped when no Temporal server is reachable. Each test creates its own proposal and removes it
afterwards."""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from stocksense_config import Settings
from stocksense_data_access import PostgresPool, TradingRepository
from stocksense_workflows.trading import TradeProposalWorkflow
from stocksense_workflows.trading_activities import ProposalRef
from temporalio.client import Client

ADDRESS = os.environ.get("TEMPORAL_ADDRESS", Settings().temporal_address)
NAMESPACE = os.environ.get("TEMPORAL_NAMESPACE", "stocksense-test")
CTX = Settings().owner_context()  # the owner workspace, seeded by migration 0022
TENANT = str(CTX.tenant_id)


def _server_up() -> bool:
    host, _, port = ADDRESS.partition(":")
    try:
        with socket.create_connection((host, int(port)), timeout=1):
            return True
    except OSError:
        return False


pytestmark = pytest.mark.skipif(not _server_up(), reason="no Temporal server at " + ADDRESS)
HERE = Path(__file__).resolve().parent
LEGAL_FROM_APPROVED = {"submitted", "filled", "partially_filled", "broker_rejected", "cancelled"}


def _worker() -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [sys.executable, str(HERE / "slow_worker.py"), ADDRESS, NAMESPACE, "0"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


async def _proposal(pool: PostgresPool, symbol: str = "INFY") -> str:
    proposal_id = f"test-{uuid.uuid4().hex[:16]}"
    snapshot = await TradingRepository(pool).market_snapshot(symbol)
    assert snapshot is not None, f"no daily bars for {symbol}"
    now = datetime.now(UTC)
    await TradingRepository(pool).insert_proposal(
        CTX,
        {
            "proposal_id": proposal_id,
            "proposal_key": f"{symbol}|buy|5|{proposal_id}",
            "symbol": symbol,
            "side": "buy",
            "horizon": 5,
            "quantity": 1,
            "limit_price": round(snapshot.last_close, 2),
            "notional": round(snapshot.last_close, 2),
            "state": "risk_checked",
            "policy_version": "policy-v1",
            "rationale": {"test": True},
            "created_known_time": now,
            "expires_at": now + timedelta(minutes=10),
        },
    )
    return proposal_id


async def _state(pool: PostgresPool, proposal_id: str) -> str:
    row = await TradingRepository(pool).get_proposal(CTX, proposal_id)
    assert row is not None
    return str(row["state"])


async def _cleanup(pool: PostgresPool, proposal_id: str) -> None:
    async with pool.connection() as conn:
        await conn.execute(
            "DELETE FROM trading.fills WHERE client_order_id IN (SELECT client_order_id FROM "
            "trading.orders WHERE proposal_id = $1)",
            proposal_id,
        )
        await conn.execute(
            "DELETE FROM trading.order_transitions WHERE client_order_id IN "
            "(SELECT client_order_id FROM trading.orders WHERE proposal_id = $1)",
            proposal_id,
        )
        await conn.execute("DELETE FROM trading.orders WHERE proposal_id = $1", proposal_id)
        await conn.execute("DELETE FROM trading.proposals WHERE proposal_id = $1", proposal_id)


def test_an_unanswered_proposal_expires_and_is_never_executed() -> None:
    async def scenario() -> None:
        pool = PostgresPool(Settings().postgres_dsn)
        await pool.open()
        client = await Client.connect(ADDRESS, namespace=NAMESPACE)
        worker = _worker()
        proposal_id = await _proposal(pool)
        try:
            result = await client.execute_workflow(
                TradeProposalWorkflow.run,
                ProposalRef(proposal_id, tenant_id=TENANT, ttl_seconds=3),
                id=f"trade-expiry-{proposal_id}",
                task_queue="stocksense",
            )
            assert result["state"] == "expired"
            assert await _state(pool, proposal_id) == "expired"
            orders = await TradingRepository(pool).list_orders(CTX, 200)
            assert not any(o["proposal_id"] == proposal_id for o in orders)
        finally:
            worker.terminate()
            worker.wait()
            await _cleanup(pool, proposal_id)
            await pool.close()

    asyncio.run(scenario())


def test_a_rejected_proposal_never_reaches_the_broker() -> None:
    async def scenario() -> None:
        pool = PostgresPool(Settings().postgres_dsn)
        await pool.open()
        client = await Client.connect(ADDRESS, namespace=NAMESPACE)
        worker = _worker()
        proposal_id = await _proposal(pool)
        try:
            handle = await client.start_workflow(
                TradeProposalWorkflow.run,
                ProposalRef(proposal_id, tenant_id=TENANT, ttl_seconds=120),
                id=f"trade-reject-{proposal_id}",
                task_queue="stocksense",
            )
            await _wait_for(lambda: _state(pool, proposal_id), "awaiting_approval")
            await handle.signal(TradeProposalWorkflow.reject, "test-user")
            result = await handle.result()
            assert result["state"] == "rejected"
            orders = await TradingRepository(pool).list_orders(CTX, 200)
            assert not any(o["proposal_id"] == proposal_id for o in orders)
        finally:
            worker.terminate()
            worker.wait()
            await _cleanup(pool, proposal_id)
            await pool.close()

    asyncio.run(scenario())


def test_an_approved_order_goes_through_the_oms_with_a_legal_transition_path() -> None:
    async def scenario() -> None:
        pool = PostgresPool(Settings().postgres_dsn)
        await pool.open()
        repo = TradingRepository(pool)
        client = await Client.connect(ADDRESS, namespace=NAMESPACE)
        worker = _worker()
        proposal_id = await _proposal(pool)
        try:
            handle = await client.start_workflow(
                TradeProposalWorkflow.run,
                ProposalRef(proposal_id, tenant_id=TENANT, ttl_seconds=120),
                id=f"trade-approve-{proposal_id}",
                task_queue="stocksense",
            )
            await _wait_for(lambda: _state(pool, proposal_id), "awaiting_approval")
            await handle.signal(TradeProposalWorkflow.approve, "test-user")
            result = await handle.result()
            assert result["state"] in LEGAL_FROM_APPROVED, result
            orders = [
                o for o in await repo.list_orders(CTX, 200) if o["proposal_id"] == proposal_id
            ]
            assert len(orders) == 1
            steps = await repo.transitions_of(CTX, orders[0]["client_order_id"])
            assert steps[0]["from_state"] == "approved", "the first step must start from approved"
            assert all(s["from_state"] != "proposed" for s in steps)
        finally:
            worker.terminate()
            worker.wait()
            await _cleanup(pool, proposal_id)
            await pool.close()

    asyncio.run(scenario())


def test_the_kill_switch_cancels_an_approved_order_instead_of_sending_it() -> None:
    async def scenario() -> None:
        pool = PostgresPool(Settings().postgres_dsn)
        await pool.open()
        repo = TradingRepository(pool)
        client = await Client.connect(ADDRESS, namespace=NAMESPACE)
        worker = _worker()
        proposal_id = await _proposal(pool)
        await repo.set_killswitch(CTX, active=True, reason="test", by="test", at=datetime.now(UTC))
        try:
            handle = await client.start_workflow(
                TradeProposalWorkflow.run,
                ProposalRef(proposal_id, tenant_id=TENANT, ttl_seconds=120),
                id=f"trade-kill-{proposal_id}",
                task_queue="stocksense",
            )
            await _wait_for(lambda: _state(pool, proposal_id), "awaiting_approval")
            await handle.signal(TradeProposalWorkflow.approve, "test-user")
            result = await handle.result()
            assert result["state"] == "cancelled"
            orders = [
                o for o in await repo.list_orders(CTX, 200) if o["proposal_id"] == proposal_id
            ]
            assert orders[0]["state"] == "cancelled"
            assert not any(
                s["to_state"] == "submitted"
                for s in await repo.transitions_of(CTX, orders[0]["client_order_id"])
            )
        finally:
            await repo.set_killswitch(
                CTX, active=False, reason="test cleared", by="test", at=datetime.now(UTC)
            )
            worker.terminate()
            worker.wait()
            await _cleanup(pool, proposal_id)
            await pool.close()

    asyncio.run(scenario())


async def _wait_for(read, wanted: str, timeout: float = 30.0) -> None:  # type: ignore[no-untyped-def]
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        if await read() == wanted:
            return
        await asyncio.sleep(0.3)
    raise AssertionError(f"state never reached {wanted}")
