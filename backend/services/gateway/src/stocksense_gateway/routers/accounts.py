"""Accounts and workspaces over the tenant service (REMAINING-WORK A-34, K-01, K-02):
registration, email login, refresh rotation, logout, `/me`, workspace switching and members.

Register, login, refresh and logout are public: they are how a client obtains a token. Everything
else sits behind `require_auth`, and the workspace always comes from the verified token. When the
tenant service is not configured the public routes answer 503 and the single-owner login in
`routers/auth.py` keeps working.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from stocksense_tenancy import TenantContext
from stocksense_tenant import (
    AuthenticationError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    SuspendedError,
    TenantError,
    TenantService,
    Tokens,
    ValidationError,
)

from stocksense_gateway.auth import tenant_of

_STATUS: dict[type[TenantError], int] = {
    AuthenticationError: 401,
    ValidationError: 422,
    ConflictError: 409,
    ForbiddenError: 403,
    NotFoundError: 404,
    SuspendedError: 403,
}

public = APIRouter()
private = APIRouter()


def _service(request: Request) -> TenantService:
    service = getattr(request.app.state.app_state, "tenant_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail="accounts are not enabled on this deployment")
    return service  # type: ignore[no-any-return]


def _fail(exc: TenantError) -> HTTPException:
    return HTTPException(status_code=_STATUS.get(type(exc), 400), detail=str(exc))


def _meta(request: Request) -> dict[str, Any]:
    client = request.client
    return {
        "request_id": request.headers.get("X-Request-ID"),
        "ip": client.host if client else None,
    }


class TokenResponse(BaseModel):
    model_config = ConfigDict(frozen=True)
    access_token: str
    refresh_token: str
    expires_in: int
    tenant_id: uuid.UUID
    role: str

    @classmethod
    def of(cls, tokens: Tokens) -> TokenResponse:
        return cls(
            access_token=tokens.access_token,
            refresh_token=tokens.refresh_token,
            expires_in=tokens.expires_in,
            tenant_id=tokens.tenant_id,
            role=tokens.role,
        )


class RegisterRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    email: str
    password: str
    workspace_name: str | None = None


class RegisterResponse(TokenResponse):
    user_id: uuid.UUID


class EmailLoginRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    email: str
    password: str
    tenant_id: uuid.UUID | None = None


class RefreshRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    refresh_token: str


@public.post("/auth/register", response_model=RegisterResponse, status_code=201)
async def register(body: RegisterRequest, request: Request) -> RegisterResponse:
    try:
        done = await _service(request).register(
            body.email, body.password, body.workspace_name, **_meta(request)
        )
    except TenantError as exc:
        raise _fail(exc) from exc
    return RegisterResponse(**TokenResponse.of(done.tokens).model_dump(), user_id=done.user_id)


@public.post("/auth/session", response_model=TokenResponse)
async def email_login(body: EmailLoginRequest, request: Request) -> TokenResponse:
    try:
        tokens = await _service(request).login(
            body.email, body.password, body.tenant_id, **_meta(request)
        )
    except TenantError as exc:
        raise _fail(exc) from exc
    return TokenResponse.of(tokens)


@public.post("/auth/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest, request: Request) -> TokenResponse:
    try:
        return TokenResponse.of(await _service(request).refresh(body.refresh_token))
    except TenantError as exc:
        raise _fail(exc) from exc


@public.post("/auth/logout", status_code=204)
async def logout(body: RefreshRequest, request: Request) -> Response:
    await _service(request).logout(body.refresh_token)
    return Response(status_code=204)


# ---------------------------------------------------------------- authenticated routes


class MembershipOut(BaseModel):
    model_config = ConfigDict(frozen=True)
    tenant_id: uuid.UUID
    name: str
    role: str
    status: str


class MeResponse(BaseModel):
    model_config = ConfigDict(frozen=True)
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    role: str


class WorkspaceRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    name: str


class MemberRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    email: str
    role: str


class RoleRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    role: str


def _ctx(request: Request) -> TenantContext:
    return tenant_of(request)


Ctx = Annotated[TenantContext, Depends(_ctx)]


@private.get("/me", response_model=MeResponse)
async def me(ctx: Ctx) -> MeResponse:
    return MeResponse(user_id=ctx.user_id, tenant_id=ctx.tenant_id, role=ctx.role.value)


@private.get("/me/tenants", response_model=list[MembershipOut])
async def my_tenants(request: Request, ctx: Ctx) -> list[MembershipOut]:
    found = await _service(request).memberships(ctx.user_id)
    return [MembershipOut(**vars(m)) for m in found]


@private.post("/me/tenants", response_model=TokenResponse, status_code=201)
async def create_workspace(body: WorkspaceRequest, request: Request, ctx: Ctx) -> TokenResponse:
    try:
        tokens = await _service(request).create_workspace(ctx.user_id, body.name, **_meta(request))
    except TenantError as exc:
        raise _fail(exc) from exc
    return TokenResponse.of(tokens)


@private.post("/me/tenants/{tenant_id}/token", response_model=TokenResponse)
async def switch_tenant(tenant_id: uuid.UUID, request: Request, ctx: Ctx) -> TokenResponse:
    try:
        tokens = await _service(request).switch_tenant(
            ctx.user_id, tenant_id, request_id=_meta(request)["request_id"]
        )
    except TenantError as exc:
        # Not a member and no such workspace look the same: no probing for workspace ids.
        raise HTTPException(status_code=404, detail="no such workspace") from exc
    return TokenResponse.of(tokens)


@private.get("/tenant/members")
async def list_members(request: Request, ctx: Ctx) -> list[dict[str, Any]]:
    return await _service(request).list_members(ctx)


class BrokerConnectIn(BaseModel):
    model_config = ConfigDict(frozen=True)
    provider: str
    credentials: str


@private.get("/tenant/broker-connections")
async def list_connections(request: Request, ctx: Ctx) -> list[dict[str, Any]]:
    return await _service(request).list_broker_connections(ctx)


@private.post("/tenant/broker-connections", status_code=201)
async def connect_broker(body: BrokerConnectIn, request: Request, ctx: Ctx) -> dict[str, str]:
    """Store a broker credential, encrypted under the workspace's own key. The credential is never
    returned or logged; only the connection's id and provider come back."""
    try:
        connection_id = await _service(request).connect_broker(
            ctx, body.provider, body.credentials, request_id=_meta(request)["request_id"]
        )
    except TenantError as exc:
        raise _fail(exc) from exc
    return {"connection_id": str(connection_id), "provider": body.provider}


@private.delete("/tenant/broker-connections/{connection_id}", status_code=204)
async def disconnect_broker(connection_id: uuid.UUID, request: Request, ctx: Ctx) -> Response:
    try:
        await _service(request).disconnect_broker(
            ctx, connection_id, request_id=_meta(request)["request_id"]
        )
    except TenantError as exc:
        raise _fail(exc) from exc
    return Response(status_code=204)


@private.post("/tenant/export")
async def export_workspace(request: Request, ctx: Ctx) -> dict[str, Any]:
    """Everything the workspace owns, as one JSON document (owners only; audited)."""
    try:
        return await _service(request).export_tenant(ctx, request_id=_meta(request)["request_id"])
    except TenantError as exc:
        raise _fail(exc) from exc


class DeleteIn(BaseModel):
    model_config = ConfigDict(frozen=True)
    confirm_name: str


@private.post("/tenant/delete", status_code=202)
async def delete_workspace(body: DeleteIn, request: Request, ctx: Ctx) -> dict[str, Any]:
    """Start deleting the workspace. The owner types its name to confirm; it is suspended now and
    destroyed by the platform after the retention window."""
    try:
        requested = await _service(request).request_deletion(
            ctx, confirm_name=body.confirm_name, request_id=_meta(request)["request_id"]
        )
    except TenantError as exc:
        raise _fail(exc) from exc
    return {"status": "pending_deletion", "requested_at": requested.isoformat()}


@private.get("/tenant/support-sessions")
async def support_sessions(request: Request, ctx: Ctx) -> list[dict[str, Any]]:
    """Who has asked to look at this workspace, and what was approved (owners only)."""
    try:
        return await _service(request).list_support_sessions(ctx)
    except TenantError as exc:
        raise _fail(exc) from exc


class SupportApproveIn(BaseModel):
    model_config = ConfigDict(frozen=True)
    minutes: int = 60


@private.post("/tenant/support-sessions/{session_id}/approve")
async def approve_support(
    session_id: uuid.UUID, body: SupportApproveIn, request: Request, ctx: Ctx
) -> dict[str, str]:
    """Let a requested support session in, read-only, for a limited time (at most four hours)."""
    try:
        expires = await _service(request).approve_support_session(
            ctx, session_id, minutes=body.minutes, request_id=_meta(request)["request_id"]
        )
    except TenantError as exc:
        raise _fail(exc) from exc
    return {"expires_at": expires.isoformat()}


@private.delete("/tenant/support-sessions/{session_id}", status_code=204)
async def end_support(session_id: uuid.UUID, request: Request, ctx: Ctx) -> Response:
    try:
        await _service(request).end_support_session(
            ctx, session_id, request_id=_meta(request)["request_id"]
        )
    except TenantError as exc:
        raise _fail(exc) from exc
    return Response(status_code=204)


@private.get("/tenant/audit")
async def tenant_audit(
    request: Request, ctx: Ctx, before: int | None = None, limit: int = 50
) -> dict[str, Any]:
    """The workspace's own audit trail, newest first (A-52). Owners only."""
    try:
        return await _service(request).audit_entries(ctx, before=before, limit=limit)
    except TenantError as exc:
        raise _fail(exc) from exc


@private.post("/tenant/members", status_code=201)
async def add_member(body: MemberRequest, request: Request, ctx: Ctx) -> dict[str, str]:
    try:
        user_id = await _service(request).add_member(
            ctx, body.email, body.role, request_id=_meta(request)["request_id"]
        )
    except TenantError as exc:
        raise _fail(exc) from exc
    return {"user_id": str(user_id)}


@private.patch("/tenant/members/{user_id}", status_code=204)
async def change_role(
    user_id: uuid.UUID, body: RoleRequest, request: Request, ctx: Ctx
) -> Response:
    try:
        await _service(request).change_role(
            ctx, user_id, body.role, request_id=_meta(request)["request_id"]
        )
    except TenantError as exc:
        raise _fail(exc) from exc
    return Response(status_code=204)


@private.delete("/tenant/members/{user_id}", status_code=204)
async def remove_member(user_id: uuid.UUID, request: Request, ctx: Ctx) -> Response:
    try:
        await _service(request).remove_member(ctx, user_id, request_id=_meta(request)["request_id"])
    except TenantError as exc:
        raise _fail(exc) from exc
    return Response(status_code=204)
