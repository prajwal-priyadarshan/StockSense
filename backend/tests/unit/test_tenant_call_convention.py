"""Every method of a class T repository takes the caller's TenantContext first (A-26).

The convention is what makes "forgot to scope the query" impossible to write: there is no way to
call a tenant-owned repository without saying whose data it is. No default and no Optional, so a
caller cannot pass nothing and fall through to an unscoped query.

A method that genuinely reads across tenants (a platform job) must be listed in
`CROSS_TENANT_METHODS` with the reason, which keeps each exception visible in review.
"""

from __future__ import annotations

import inspect
from typing import get_type_hints

import pytest
from stocksense_data_access import (
    AlertsRepository,
    AnalysisReportsRepository,
    ConversationsRepository,
    TradingRepository,
    WatchlistRepository,
)
from stocksense_tenancy import TenantContext

TENANT_REPOSITORIES = [
    AlertsRepository,
    AnalysisReportsRepository,
    ConversationsRepository,
    TradingRepository,
    WatchlistRepository,
]

# (class name, method) -> why it is allowed to take no context.
CROSS_TENANT_METHODS: dict[tuple[str, str], str] = {
    ("TradingRepository", "market_snapshot"): "reads market.bars_1d only, a shared class S table",
    ("WatchlistRepository", "active_symbols_by_tenant"): (
        "the tick ingestor's union over active workspaces; goes through "
        "platform.active_watchlist_symbols, which returns only (workspace, symbol)"
    ),
}


def _public_methods(cls: type) -> list[tuple[str, object]]:
    return [
        (name, member)
        for name, member in inspect.getmembers(cls, inspect.isfunction)
        if not name.startswith("_")
    ]


@pytest.mark.parametrize("repo", TENANT_REPOSITORIES, ids=lambda r: r.__name__)
def test_every_public_method_takes_a_tenant_context_first(repo: type) -> None:
    offenders: list[str] = []
    for name, method in _public_methods(repo):
        if (repo.__name__, name) in CROSS_TENANT_METHODS:
            continue
        params = list(inspect.signature(method).parameters.values())  # type: ignore[arg-type]
        first = params[1] if len(params) > 1 else None  # params[0] is self
        if first is None or first.name != "ctx":
            offenders.append(f"{repo.__name__}.{name}: first parameter is not `ctx`")
            continue
        if first.default is not inspect.Parameter.empty:
            offenders.append(f"{repo.__name__}.{name}: `ctx` has a default")
        hint = get_type_hints(method).get("ctx")
        if hint is not TenantContext:
            offenders.append(
                f"{repo.__name__}.{name}: `ctx` is annotated {hint}, not TenantContext"
            )
    assert not offenders, "\n".join(offenders)


def test_the_convention_test_sees_methods() -> None:
    """Guards the guard: an empty method list would make the test above pass for nothing."""
    assert sum(len(_public_methods(r)) for r in TENANT_REPOSITORIES) >= 30
