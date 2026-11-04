"""JWT auth for the single StockSense user (TRD §7.1, PHASE-02 §6.8.1)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

import jwt
from fastapi import HTTPException, Request

_ALGORITHM = "HS256"
DEFAULT_TTL = timedelta(hours=12)


def create_token(secret: str, subject: str, now: datetime, ttl: timedelta = DEFAULT_TTL) -> str:
    payload = {"sub": subject, "iat": int(now.timestamp()), "exp": int((now + ttl).timestamp())}
    return jwt.encode(payload, secret, algorithm=_ALGORITHM)


def verify_token(secret: str, token: str) -> str:
    """The token's subject if valid; raises `HTTPException(401)` otherwise."""
    try:
        payload = jwt.decode(token, secret, algorithms=[_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="invalid or expired token") from exc
    return str(payload["sub"])


def require_auth(secret: str) -> Callable[[Request], str]:
    """A FastAPI dependency factory: extracts and verifies the `Authorization: Bearer` header."""

    def dependency(request: Request) -> str:
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="missing bearer token")
        token = auth_header.removeprefix("Bearer ")
        return verify_token(secret, token)

    return dependency
