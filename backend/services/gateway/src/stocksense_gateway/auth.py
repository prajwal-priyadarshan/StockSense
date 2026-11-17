"""Request authentication: verifies the bearer access token and resolves the caller's
`TenantContext` from its claims (ADR-0014, REMAINING-WORK A-71). The tenant always comes from the
verified token, never from a header or a body field. A request without a valid token never reaches
a handler, so no handler can run without a tenant."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import HTTPException, Request
from stocksense_quotas import Dimension, QuotaExceeded
from stocksense_security import AccessClaims, KeyRing, TokenError, verify_access_token
from stocksense_tenancy import Role, TenantContext


def require_auth(keys: KeyRing) -> Callable[[Request], Awaitable[AccessClaims | None]]:
    """A FastAPI dependency factory: verifies the bearer token and sets `request.state.ctx`."""

    async def dependency(request: Request) -> AccessClaims | None:
        state = request.app.state.app_state
        settings = getattr(state, "settings", None)
        if getattr(settings, "auth_disabled", False):  # local only
            request.state.ctx = state.owner_ctx
            return None
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="missing bearer token")
        try:
            claims = verify_access_token(
                keys, auth_header.removeprefix("Bearer "), now=state.clock.now()
            )
            role = Role(claims.role)
        except (TokenError, ValueError) as exc:
            raise HTTPException(status_code=401, detail="invalid or expired token") from exc
        request.state.ctx = TenantContext(tenant_id=claims.tid, user_id=claims.sub, role=role)
        await _refuse_if_unavailable(state, claims.tid)
        return claims

    return dependency


def require_trader(request: Request) -> TenantContext:
    """The caller's context, only if their role may approve trades or touch the kill switch."""
    ctx = tenant_of(request)
    if not ctx.can_trade():
        raise HTTPException(status_code=403, detail="your role cannot trade")
    return ctx


def require_writer(request: Request) -> TenantContext:
    """The caller's context, only if their role may change anything. Viewers are read-only."""
    ctx = tenant_of(request)
    if not ctx.can_write():
        raise HTTPException(status_code=403, detail="your role is read-only")
    return ctx


def tenant_of(request: Request) -> TenantContext:
    """The authenticated caller's tenant context. Only valid on routes behind `require_auth`."""
    ctx = getattr(request.state, "ctx", None)
    if not isinstance(ctx, TenantContext):
        raise HTTPException(status_code=401, detail="no tenant context")
    return ctx


async def enforce_rate_limit(request: Request) -> None:
    """Counts the request against the caller's tenant API quota (A-45). Runs after `require_auth`.
    A deployment without a quota service (tests, tools) is not limited."""
    quota = getattr(request.app.state.app_state, "quota", None)
    if quota is None:
        return
    try:
        await quota.consume(tenant_of(request), Dimension.API_REQUESTS)
    except QuotaExceeded as exc:
        retry = max(
            1, int((exc.reset_at - request.app.state.app_state.clock.now()).total_seconds())
        )
        raise HTTPException(
            status_code=429,
            detail=f"rate limit of {exc.limit} requests reached; try again in {retry}s",
            headers={"Retry-After": str(retry)},
        ) from exc
    except Exception:  # noqa: BLE001 - a counter outage must not take the API down
        logging.getLogger(__name__).warning("rate_limit_store_unavailable", exc_info=True)


TENANT_STATUS_TTL_SECONDS = 30.0  # a suspension reaches live tokens within this long (A-38)
_status_cache: dict[uuid.UUID, tuple[float, str | None]] = {}


async def _refuse_if_unavailable(state: Any, tenant_id: uuid.UUID) -> None:
    """A suspended or deleted workspace gets no data even while its access token is still valid.
    The status comes from the tenant service and is cached for a short time; without a tenant
    service (local development) nothing is checked, and if the lookup fails the request goes
    through on the cached or unknown status rather than taking the API down."""
    service = getattr(state, "tenant_service", None)
    if service is None:
        return
    now = time.monotonic()
    hit = _status_cache.get(tenant_id)
    if hit is None or now - hit[0] >= TENANT_STATUS_TTL_SECONDS:
        try:
            status = await service.tenant_status(tenant_id)
            _status_cache[tenant_id] = (now, status)
        except Exception:  # noqa: BLE001
            logging.getLogger(__name__).warning("tenant_status_unavailable", exc_info=True)
            status = hit[1] if hit else None
    else:
        status = hit[1]
    if status is not None and status != "active":
        raise HTTPException(status_code=403, detail=f"this workspace is {status.replace('_', ' ')}")
