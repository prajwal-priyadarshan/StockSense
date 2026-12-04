"""Durability against a real Temporal server (PHASE-06 acceptance: killing a worker mid-analysis
resumes the run without duplicate work). Skipped when no server is reachable."""

from __future__ import annotations

import asyncio
import os
import random
import signal
import socket
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pytest
from stocksense_config import Settings
from stocksense_workflows.client import start_deep_analysis
from temporalio.client import Client

TENANT = str(Settings().owner_tenant_id)
ADDRESS = os.environ.get("TEMPORAL_ADDRESS", Settings().temporal_address)
NAMESPACE = os.environ.get("TEMPORAL_NAMESPACE", "stocksense-test")
HERE = Path(__file__).resolve().parent


def _server_up() -> bool:
    host, _, port = ADDRESS.partition(":")
    try:
        with socket.create_connection((host, int(port)), timeout=1):
            return True
    except OSError:
        return False


pytestmark = pytest.mark.skipif(not _server_up(), reason="no Temporal server at " + ADDRESS)


def _worker(seconds: float) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [sys.executable, str(HERE / "slow_worker.py"), ADDRESS, NAMESPACE, str(seconds)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


async def _progress(client: Client, workflow_id: str) -> list[str]:
    handle = client.get_workflow_handle(workflow_id)
    return await handle.query("progress")  # type: ignore[no-any-return]


def test_killing_the_worker_mid_analysis_resumes_it_without_duplicate_work() -> None:
    async def scenario() -> None:
        client = await Client.connect(ADDRESS, namespace=NAMESPACE)
        snapshot = date(2000, 1, 1) + timedelta(days=random.randrange(1, 9000))
        handle = await start_deep_analysis(
            client, tenant_id=TENANT, symbol="RESUMETEST", horizon=1, snapshot=snapshot
        )

        first = _worker(seconds=8)  # the slow narrator keeps the run in the "narrate" stage
        try:
            for _ in range(60):
                if "narrate" in await _progress(client, handle.id):
                    break
                await asyncio.sleep(0.5)
            else:
                pytest.fail("the run never reached the narrate stage")
        finally:
            first.send_signal(signal.SIGKILL)  # a hard crash, not a graceful shutdown
            first.wait()

        second = _worker(seconds=0)  # a fresh worker with the real activities
        try:
            # The killed attempt is retried after the narration timeout (30 s), then completes.
            result = await asyncio.wait_for(handle.result(), timeout=150)
        finally:
            second.terminate()
            second.wait()

        # The second reading happens only when a model wrote the narrative.
        fixed = [s for s in result["stages"] if not s.startswith("agent:") and s != "critique"]
        assert fixed == [
            "pin_snapshot", "run_analysts", "skeptic_review", "read_belief", "narrate", "save",
            "done",
        ]  # fmt: skip
        # A made-up symbol has no history: every analyst is reported failed and the run completes.
        assert result["partial"] is True
        assert result["workflow_id"] == handle.id

        history = [e async for e in handle.fetch_history_events()]
        saved = [
            e
            for e in history
            if e.HasField("activity_task_scheduled_event_attributes")
            and e.activity_task_scheduled_event_attributes.activity_type.name
            == "save_analysis_report"
        ]
        pinned = [
            e
            for e in history
            if e.HasField("activity_task_scheduled_event_attributes")
            and e.activity_task_scheduled_event_attributes.activity_type.name == "pin_snapshot"
        ]
        assert len(saved) == 1, "the report must be saved exactly once"
        assert len(pinned) == 1, "a completed step must not run again on resume"

    asyncio.run(scenario())


def test_starting_the_same_snapshot_twice_joins_one_run_instead_of_doing_the_work_twice() -> None:
    async def scenario() -> None:
        client = await Client.connect(ADDRESS, namespace=NAMESPACE)
        snapshot = date(2000, 1, 1) + timedelta(days=random.randrange(9000, 18000))
        worker = _worker(seconds=0)
        try:
            first = await start_deep_analysis(
                client, tenant_id=TENANT, symbol="CACHETEST", horizon=5, snapshot=snapshot
            )
            second = await start_deep_analysis(
                client, tenant_id=TENANT, symbol="CACHETEST", horizon=5, snapshot=snapshot
            )
            assert first.id == second.id
            result = await asyncio.wait_for(first.result(), timeout=120)

            # Asking again after it has finished answers with that run, not an error.
            third = await start_deep_analysis(
                client, tenant_id=TENANT, symbol="CACHETEST", horizon=5, snapshot=snapshot
            )
            assert third.id == first.id
            assert await third.result() == result
        finally:
            worker.terminate()
            worker.wait()

    asyncio.run(scenario())


def test_an_eod_run_on_a_holiday_is_a_clean_no_op() -> None:
    async def scenario() -> None:
        client = await Client.connect(ADDRESS, namespace=NAMESPACE)
        worker = _worker(seconds=0)
        try:
            result = await client.execute_workflow(
                "EodWorkflow",
                "2025-12-25",
                id=f"eod-holiday-test-{time.time_ns()}",
                task_queue="stocksense",
            )
        finally:
            worker.terminate()
            worker.wait()
        assert result == {"as_of": "2025-12-25", "skipped": "not a trading day"}

    asyncio.run(scenario())
