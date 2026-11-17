"""Errors the tenant service raises. Messages are safe to show a client; they never say which
half of a credential was wrong, or whether an email exists."""

from __future__ import annotations


class TenantError(Exception):
    """Base class. `code` is a stable machine-readable reason."""

    code = "tenant_error"


class AuthenticationError(TenantError):
    code = "authentication_failed"


class ValidationError(TenantError):
    code = "invalid_input"


class ConflictError(TenantError):
    code = "conflict"


class ForbiddenError(TenantError):
    code = "forbidden"


class NotFoundError(TenantError):
    code = "not_found"


class SuspendedError(TenantError):
    code = "tenant_suspended"
