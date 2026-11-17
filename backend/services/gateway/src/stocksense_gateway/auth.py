"""Request authentication: verifies the bearer access token and resolves the caller's
`TenantContext` from its claims (ADR-0014, REMAINING-WORK A-71). The tenant always comes from the
verified token, never from a header or a body field. A request without a valid token never reaches
a handler, so no handler can run without a tenant."""

from __future__ import annotations

import logging
from collections.abc import Callable

from fastapi import HTTPException, Request
from stocksense_quotas import Dimension, QuotaExceeded
from stocksense_security import AccessClaims, KeyRing, TokenError, verify_access_token
from stocksense_tenancy import Role, TenantContext


def require_auth(keys: KeyRing) -> Callable[[Request], AccessClaims | None]:
    """A FastAPI dependency factory: verifies the bearer token and sets `request.state.ctx`."""

    def dependency(request: Request) -> AccessClaims | None:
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
