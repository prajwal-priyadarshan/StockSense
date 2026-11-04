"""Per-run isolation (PHASE-01 §6.10.4). Replay must never leak into live topics or the live
database (Phase 00 risk table: "Replay leaking into live data -> separate topic prefix and
database per replay run").
"""

from __future__ import annotations

import re

_RUN_ID_RE = re.compile(r"^[a-z0-9_]{1,40}$")


def validate_run_id(run_id: str) -> None:
    if not _RUN_ID_RE.match(run_id):
        raise ValueError(f"invalid replay run_id: {run_id!r} (expected [a-z0-9_]{{1,40}})")


def isolated_topic(run_id: str, topic: str) -> str:
    """The isolated topic name for `topic` under this replay run - never collides with live
    traffic on the same broker."""
    validate_run_id(run_id)
    return f"replay.{run_id}.{topic}"


def isolated_schema(run_id: str) -> str:
    """The isolated Postgres schema name for this replay run's ledger tables."""
    validate_run_id(run_id)
    return f"replay_{run_id}"
