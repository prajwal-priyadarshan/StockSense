"""What each analyst agent said (`ledger.agent_reports`). Shared market analysis: appended only,
and an unchanged report is stored once."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from stocksense_data_access.postgres import PostgresPool

_COLUMNS = (
    "report_id, symbol, agent, as_of, status, stance, summary, evidence, metrics, "
    "data_through, known_time"
)


def _row(record: Mapping[str, Any]) -> dict[str, Any]:
    row = dict(record)
    for key in ("evidence", "metrics"):
        if isinstance(row[key], str):
            row[key] = json.loads(row[key])
    return row


class AgentReportsRepository:
    def __init__(self, pool: PostgresPool) -> None:
        self._pool = pool

    async def save_many(self, rows: Sequence[Mapping[str, Any]]) -> None:
        if not rows:
            return
        async with self._pool.transaction() as conn:
            await conn.executemany(
                f"INSERT INTO ledger.agent_reports ({_COLUMNS}) "  # noqa: S608 - fixed columns
                "VALUES ($1,$2,$3,$4,$5,$6,$7,$8::jsonb,$9::jsonb,$10,$11) "
                "ON CONFLICT (report_id) DO NOTHING",
                [
                    (
                        r["report_id"],
                        r["symbol"],
                        r["agent"],
                        r["as_of"],
                        r["status"],
                        r["stance"],
                        r["summary"],
                        json.dumps(r["evidence"]),
                        json.dumps(r["metrics"]),
                        r["data_through"],
                        r["known_time"],
                    )
                    for r in rows
                ],
            )

    async def latest_for_symbol(self, symbol: str) -> list[dict[str, Any]]:
        """Each agent's newest report on `symbol`, by agent name."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                f"SELECT DISTINCT ON (agent) {_COLUMNS} FROM ledger.agent_reports "  # noqa: S608
                "WHERE symbol = $1 ORDER BY agent, as_of DESC, known_time DESC",
                symbol,
            )
        return [_row(r) for r in rows]

    async def latest_stances(self) -> list[dict[str, Any]]:
        """Each agent's newest status and stance on every symbol."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "SELECT DISTINCT ON (symbol, agent) symbol, agent, as_of, status, stance "
                "FROM ledger.agent_reports ORDER BY symbol, agent, as_of DESC, known_time DESC"
            )
        return [dict(r) for r in rows]

    async def stance_changes(self, since: date) -> list[dict[str, Any]]:
        """Where an agent's newest view, dated `since` or later, differs from the one it held on
        the day before it looked."""
        async with self._pool.connection() as conn:
            rows = await conn.fetch(
                "WITH per_day AS ("
                "SELECT DISTINCT ON (symbol, agent, as_of) symbol, agent, as_of, stance "
                "FROM ledger.agent_reports WHERE status = 'ok' "
                "ORDER BY symbol, agent, as_of, known_time DESC), "
                "ranked AS (SELECT *, "
                "lag(stance) OVER (PARTITION BY symbol, agent ORDER BY as_of) AS previous, "
                "row_number() OVER (PARTITION BY symbol, agent ORDER BY as_of DESC) AS newest "
                "FROM per_day) "
                "SELECT symbol, agent, as_of, stance, previous FROM ranked "
                "WHERE newest = 1 AND previous <> stance AND as_of >= $1 "
                "ORDER BY symbol, agent",
                since,
            )
        return [dict(r) for r in rows]
