"""Tenant-scoped object-store keys (REMAINING-WORK A-55). The only place a tenant prefix is built,
so nothing outside this helper can write under, or read from, another tenant's prefix."""

from __future__ import annotations

import re
import uuid

_PART = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def tenant_prefix(tenant_id: uuid.UUID) -> str:
    return f"tenants/{tenant_id}/"


def tenant_object_key(tenant_id: uuid.UUID, *parts: str) -> str:
    """`tenants/{tenant_id}/part/part`. Parts cannot be empty, contain a slash, or be `..`."""
    if not parts:
        raise ValueError("an object key needs at least one part")
    for part in parts:
        if not _PART.match(part) or part in {".", ".."} or ".." in part:
            raise ValueError(f"invalid object key part {part!r}")
    return tenant_prefix(tenant_id) + "/".join(parts)
