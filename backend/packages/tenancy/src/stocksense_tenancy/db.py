"""The transaction helper that makes row-level security work (ADR-0013).

Every class T query runs inside `with_tenant`: it opens a transaction and sets `app.tenant_id` for
that transaction only (`set_config(..., is_local => true)`, the parameterisable form of
`SET LOCAL`). The setting disappears at commit or rollback, so a pooled connection never carries a
tenant into the next request. After commit PostgreSQL leaves the setting as an empty string on
that connection, so a later query that forgot `with_tenant` fails on `''::uuid` (or on an unset
setting on a fresh connection). Both fail closed; neither returns rows.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any, Protocol

from stocksense_tenancy.context import TenantContext


class SupportsTransaction(Protocol):
    def transaction(self) -> AbstractAsyncContextManager[Any]: ...


@asynccontextmanager
async def with_tenant(pool: SupportsTransaction, ctx: TenantContext) -> AsyncIterator[Any]:
    """Yield a connection inside a transaction scoped to `ctx.tenant_id`."""
    async with pool.transaction() as conn:
        await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(ctx.tenant_id))
        yield conn
