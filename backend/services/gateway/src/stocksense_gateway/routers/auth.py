"""POST /v1/auth/login: exchanges the single user's password for a JWT (TRD §7.1's "JWT auth for
single user, credentials in secrets"). Not covered by `require_auth` — this is how a client gets
a token in the first place.
"""

from __future__ import annotations

import hmac

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from stocksense_security import issue_access_token

router = APIRouter()


class LoginRequest(BaseModel):
    model_config = ConfigDict(frozen=True)
    password: str


class LoginResponse(BaseModel):
    model_config = ConfigDict(frozen=True)
    token: str


@router.post("/auth/login", response_model=LoginResponse)
async def login(body: LoginRequest, request: Request) -> LoginResponse:
    state = request.app.state.app_state
    expected = state.settings.gateway_login_password.get_secret_value()
    if not hmac.compare_digest(body.password.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="invalid password")
    owner = state.owner_ctx  # the single-password stand-in for registration (REMAINING-WORK A-34)
    token = issue_access_token(
        request.app.state.jwt_keys,
        user_id=owner.user_id,
        tenant_id=owner.tenant_id,
        role=owner.role.value,
        now=state.clock.now(),
    )
    return LoginResponse(token=token)
