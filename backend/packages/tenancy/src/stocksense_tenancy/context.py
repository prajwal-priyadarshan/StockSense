"""The tenant context: who is acting, for which tenant, and with what limits (MULTI-TENANCY §4)."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType

SYSTEM_USER_ID = uuid.UUID("00000000-0000-0000-0000-0000000000f0")
# A valid UUID that is never a tenant (TenantContext rejects it). Setting `app.tenant_id` to it
# makes the strict tenant policy match nothing instead of raising, for the few reads scoped by user
# rather than by tenant (the "my workspaces" lookup).
NO_TENANT = uuid.UUID(int=0)


class Role(StrEnum):
    OWNER = "owner"
    TRADER = "trader"
    MEMBER = "member"
    VIEWER = "viewer"
    SYSTEM = "system"  # a job or workflow acting for one tenant, not a person
    PLATFORM_ADMIN = "platform_admin"
    PLATFORM_SUPPORT = "platform_support"


@dataclass(frozen=True)
class TenantContext:
    """Resolved once per request from a verified token, then passed explicitly to everything that
    touches tenant data. There is deliberately no default and no module-level "current tenant"."""

    tenant_id: uuid.UUID
    user_id: uuid.UUID
    role: Role
    plan: str = "free"
    quotas: Mapping[str, int] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        if not isinstance(self.tenant_id, uuid.UUID) or not isinstance(self.user_id, uuid.UUID):
            raise TypeError("tenant_id and user_id must be uuid.UUID values")
        if self.tenant_id.int == 0:
            raise ValueError("the nil UUID is not a tenant")
        object.__setattr__(self, "quotas", MappingProxyType(dict(self.quotas)))

    @classmethod
    def for_system(cls, tenant_id: uuid.UUID) -> TenantContext:
        """A job or workflow acting for one tenant. It still carries exactly one tenant."""
        return cls(tenant_id=tenant_id, user_id=SYSTEM_USER_ID, role=Role.SYSTEM)

    def can_trade(self) -> bool:
        return self.role in {Role.OWNER, Role.TRADER, Role.SYSTEM}

    def can_write(self) -> bool:
        return self.role in {Role.OWNER, Role.TRADER, Role.MEMBER, Role.SYSTEM}
