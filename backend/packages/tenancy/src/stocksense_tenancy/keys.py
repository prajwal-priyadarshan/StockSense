"""Tenant-scoped cache keys (MULTI-TENANCY §6). The only place a `t:` key is built."""

from __future__ import annotations

from stocksense_tenancy.context import TenantContext

_FORBIDDEN = (":", "*", " ")


def tenant_key(ctx: TenantContext, kind: str, *parts: str) -> str:
    """`t:{tenant_id}:{kind}[:part...]`. Parts may not contain the separator or a glob character,
    so a key cannot be forged to reach another tenant's namespace."""
    for piece in (kind, *parts):
        if not piece or any(bad in piece for bad in _FORBIDDEN):
            raise ValueError(f"invalid key component {piece!r}")
    return ":".join(("t", str(ctx.tenant_id), kind, *parts))
