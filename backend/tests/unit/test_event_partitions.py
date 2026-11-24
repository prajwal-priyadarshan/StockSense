"""The migration runner keeps `ledger.events` partitioned two years ahead, every time it runs.

`ledger.events` is partitioned by month and Postgres rejects a row with no partition. Migration 0002
created only the month it ran in and the next one, and nothing created more, so after two months any
writer would have failed. The runner now tops the partitions up on every run (`make run`).
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "run_migrations"


def _load() -> ModuleType:
    loader = SourceFileLoader("run_migrations_script", str(SCRIPT))
    spec = spec_from_loader(loader.name, loader)
    assert spec is not None
    module = module_from_spec(spec)
    loader.exec_module(module)
    return module


class _Conn:
    def __init__(self, *, has_function: bool = True) -> None:
        self.statements: list[str] = []
        self._has_function = has_function

    async def execute(self, sql: str, *args: Any) -> None:
        self.statements.append(sql)

    async def fetch(self, sql: str, *args: Any) -> list[dict[str, str]]:
        return []

    async def fetchval(self, sql: str, *args: Any) -> Any:
        return "ledger.ensure_events_partition(date)" if self._has_function else None

    @asynccontextmanager
    async def transaction(self):  # type: ignore[no-untyped-def]
        yield

    async def close(self) -> None: ...


def _run(monkeypatch: pytest.MonkeyPatch, conn: _Conn, tmp_path: Path) -> list[str]:
    module = _load()

    async def connect(dsn: str) -> _Conn:
        return conn

    monkeypatch.setattr(module.asyncpg, "connect", connect)
    monkeypatch.setattr(module, "MIGRATIONS_DIR", tmp_path)  # nothing pending
    return asyncio.run(module.run_migrations("postgresql://unused"))  # type: ignore[no-any-return]


def test_partitions_are_topped_up_even_when_no_migration_is_pending(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    conn = _Conn()
    assert _run(monkeypatch, conn, tmp_path) == []
    ensure = [s for s in conn.statements if "ensure_events_partition" in s]
    assert len(ensure) == 1
    assert "generate_series(0, 24)" in ensure[0]


def test_it_leaves_a_database_without_the_function_alone(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    conn = _Conn(has_function=False)
    _run(monkeypatch, conn, tmp_path)
    assert not any("ensure_events_partition" in s for s in conn.statements)
