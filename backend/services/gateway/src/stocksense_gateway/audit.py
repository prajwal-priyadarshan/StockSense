"""Auditing the gateway's own effectful actions (REMAINING-WORK A-51).

Trade decisions and kill-switch toggles are the actions a tenant most needs a trustworthy record of.
Where the tenant service is configured they are written to the tenant's hash-chained audit log.

* `audit_before` runs ahead of an effect that must never happen unrecorded (a trade approval). If
  the record cannot be written the request fails with 503 and nothing is done: no unaudited
  approvals.
* `audit_after` runs after an effect that must never be blocked (turning trading off). A failure to
  record it is logged loudly, not allowed to leave trading on.

Without a tenant service (local development with no accounts) neither does anything.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException, Request
from stocksense_tenancy import TenantContext

logger = logging.getLogger(__name__)


def _service(request: Request) -> Any:
    return getattr(request.app.state.app_state, "tenant_service", None)


def _meta(request: Request) -> dict[str, Any]:
    client = request.client
    return {
        "request_id": request.headers.get("X-Request-ID"),
        "ip": client.host if client else None,
    }


async def audit_before(
    request: Request, ctx: TenantContext, action: str, *, target: str, after: Any = None
) -> None:
    service = _service(request)
    if service is None:
        return
    try:
        await service.record_action(ctx, action, target=target, after=after, **_meta(request))
    except Exception as exc:  # noqa: BLE001 - fail closed: no audit, no action
        logger.error("audit_write_failed", exc_info=True, extra={"action": action})
        raise HTTPException(
            status_code=503, detail="could not record this action, so it was not done"
        ) from exc


async def audit_after(
    request: Request, ctx: TenantContext, action: str, *, target: str, after: Any = None
) -> None:
    service = _service(request)
    if service is None:
        return
    try:
        await service.record_action(ctx, action, target=target, after=after, **_meta(request))
    except Exception:  # noqa: BLE001 - never let a logging failure undo a safety action
        logger.error("audit_write_failed_after_action", exc_info=True, extra={"action": action})
