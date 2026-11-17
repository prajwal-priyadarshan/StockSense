"""StockSense tenancy package: TenantContext, with_tenant, tenant_key and TENANT_TABLES."""

from stocksense_tenancy.context import NO_TENANT, SYSTEM_USER_ID, Role, TenantContext
from stocksense_tenancy.db import with_tenant
from stocksense_tenancy.keys import tenant_key
from stocksense_tenancy.objects import tenant_object_key, tenant_prefix
from stocksense_tenancy.registry import TENANT_TABLES

__all__ = [
    "NO_TENANT",
    "SYSTEM_USER_ID",
    "TENANT_TABLES",
    "Role",
    "TenantContext",
    "tenant_key",
    "tenant_object_key",
    "tenant_prefix",
    "with_tenant",
]
