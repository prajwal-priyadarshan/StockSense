"""The Temporal integration tests run in their own namespace, so the real worker (which serves the
default namespace on the same task queue) never picks up their workflows and the tests never see
its activities. The namespace is created on first use."""

from __future__ import annotations

import asyncio
import os
import socket
from datetime import timedelta

import pytest
from stocksense_config import Settings
from temporalio.api.workflowservice.v1 import RegisterNamespaceRequest
from temporalio.client import Client
from temporalio.service import RPCError, RPCStatusCode

ADDRESS = os.environ.get("TEMPORAL_ADDRESS", Settings().temporal_address)
TEST_NAMESPACE = os.environ.get("TEMPORAL_NAMESPACE", "stocksense-test")


def _server_up() -> bool:
    host, _, port = ADDRESS.partition(":")
    try:
        with socket.create_connection((host, int(port)), timeout=1):
            return True
    except OSError:
        return False


async def _ensure_namespace() -> None:
    client = await Client.connect(ADDRESS)
    try:
        await client.workflow_service.register_namespace(
            RegisterNamespaceRequest(
                namespace=TEST_NAMESPACE,
                workflow_execution_retention_period=_days(1),
            )
        )
    except RPCError as exc:
        if exc.status != RPCStatusCode.ALREADY_EXISTS:
            raise


def _days(n: int):  # type: ignore[no-untyped-def]
    from google.protobuf.duration_pb2 import Duration

    return Duration(seconds=int(timedelta(days=n).total_seconds()))


@pytest.fixture(scope="session", autouse=True)
def _test_namespace() -> None:
    if _server_up():
        asyncio.run(_ensure_namespace())
