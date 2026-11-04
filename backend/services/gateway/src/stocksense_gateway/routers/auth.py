"""POST /v1/auth/login: exchanges the single user's password for a JWT (TRD §7.1's "JWT auth for
single user, credentials in secrets"). Not covered by `require_auth` — this is how a client gets
a token in the first place.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from stocksense_gateway.auth import create_token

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
    if body.password != state.settings.gateway_login_password.get_secret_value():
        raise HTTPException(status_code=401, detail="invalid password")
    # PyJWT itself validates `exp`/`iat` against the real wall clock (it has no injectable
    # Clock), so this only produces well-formed tokens when `state.clock` is a `LiveClock` -
    # true for every real login, since a human is authenticating in real time either way.
    token = create_token(
        state.settings.gateway_jwt_secret.get_secret_value(),
        subject=str(state.default_user_id),
        now=state.clock.now(),
    )
    return LoginResponse(token=token)
