"""Access tokens (JWT, HS256) and opaque refresh tokens (ADR-0014).

Access tokens are short-lived and carry `sub`, `tid`, `role`, `scope`, `jti`, `iat`, `exp`, with the
signing key id (`kid`) in the header so keys can rotate with an overlap window. Expiry is checked
against the *injected* clock, not the wall clock, so replays and tests are deterministic.

Refresh tokens are random, opaque and stored only as a hash. Rotation (issue a new one, revoke the
old one, and treat reuse of a revoked one as theft) is enforced by the tenant service using these
primitives.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import jwt

ALGORITHM = "HS256"
ACCESS_TTL = timedelta(minutes=15)
MIN_SECRET_BYTES = 32
_REQUIRED = ("sub", "tid", "role", "scope", "jti", "iat", "exp")


class TokenError(Exception):
    """Any reason an access token is not acceptable. The message is safe to log, not to show."""


def _kid(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()[:12]


@dataclass(frozen=True)
class KeyRing:
    """The active signing secret plus retired secrets that may still verify (the overlap window)."""

    active: str
    retired: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for secret in (self.active, *self.retired):
            if len(secret.encode()) < MIN_SECRET_BYTES:
                raise ValueError(f"a signing secret must be at least {MIN_SECRET_BYTES} bytes")

    @classmethod
    def from_secrets(cls, active: str, retired: Iterable[str] = ()) -> KeyRing:
        return cls(active=active, retired=tuple(retired))

    def verification_keys(self) -> dict[str, str]:
        return {_kid(s): s for s in (self.active, *self.retired)}


@dataclass(frozen=True)
class AccessClaims:
    sub: uuid.UUID
    tid: uuid.UUID
    role: str
    scope: str
    jti: str
    iat: datetime
    exp: datetime


def issue_access_token(
    keys: KeyRing,
    *,
    user_id: uuid.UUID,
    tenant_id: uuid.UUID,
    role: str,
    now: datetime,
    scope: str = "full",
    ttl: timedelta = ACCESS_TTL,
) -> str:
    payload = {
        "sub": str(user_id),
        "tid": str(tenant_id),
        "role": role,
        "scope": scope,
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int((now + ttl).timestamp()),
    }
    return jwt.encode(payload, keys.active, algorithm=ALGORITHM, headers={"kid": _kid(keys.active)})


def verify_access_token(
    keys: KeyRing,
    token: str,
    *,
    now: datetime,
    is_revoked: Callable[[str], bool] | None = None,
) -> AccessClaims:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise TokenError("malformed token") from exc
    if header.get("alg") != ALGORITHM:  # blocks `none` and algorithm-confusion attacks
        raise TokenError("unexpected algorithm")
    secret = keys.verification_keys().get(str(header.get("kid")))
    if secret is None:
        raise TokenError("unknown signing key")
    try:
        # Expiry is checked below against the injected clock.
        payload: dict[str, Any] = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],
            options={"verify_exp": False, "verify_iat": False, "require": list(_REQUIRED)},
        )
    except jwt.PyJWTError as exc:
        raise TokenError("invalid signature or claims") from exc
    if int(payload["exp"]) <= int(now.timestamp()):
        raise TokenError("token expired")
    if int(payload["iat"]) > int(now.timestamp()) + 60:  # a minute of clock skew is tolerated
        raise TokenError("token issued in the future")
    if is_revoked is not None and is_revoked(str(payload["jti"])):
        raise TokenError("token revoked")
    try:
        return AccessClaims(
            sub=uuid.UUID(str(payload["sub"])),
            tid=uuid.UUID(str(payload["tid"])),
            role=str(payload["role"]),
            scope=str(payload["scope"]),
            jti=str(payload["jti"]),
            iat=datetime.fromtimestamp(int(payload["iat"]), tz=now.tzinfo),
            exp=datetime.fromtimestamp(int(payload["exp"]), tz=now.tzinfo),
        )
    except ValueError as exc:
        raise TokenError("malformed claims") from exc


@dataclass(frozen=True)
class RefreshToken:
    token: str  # shown to the client once
    token_hash: str  # the only thing stored


def hash_refresh_token(token: str) -> str:
    # Refresh tokens are 256 bits of randomness, so a fast hash is sufficient (unlike passwords).
    return hashlib.sha256(token.encode()).hexdigest()


def new_refresh_token() -> RefreshToken:
    token = "rt_" + secrets.token_urlsafe(32)
    return RefreshToken(token=token, token_hash=hash_refresh_token(token))


def refresh_token_matches(token: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_refresh_token(token), stored_hash)
