from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from config import settings

logger = logging.getLogger(__name__)

# Supabase stamps every end-user access token with this audience. Service-role
# keys use "service_role" instead, so checking it keeps admin keys from being
# accepted as ordinary user sessions.
SUPABASE_AUDIENCE = "authenticated"

# Asymmetric (JWKS) projects sign with ECC P-256 or RSA. Legacy projects sign
# with the shared HS256 secret. We never mix the two lists: passing a JWKS
# public key alongside "HS256" would open the classic algorithm-confusion hole
# where an attacker signs a token *with* the public key.
ASYMMETRIC_ALGORITHMS = ["ES256", "RS256"]
SYMMETRIC_ALGORITHMS = ["HS256"]


@dataclass(frozen=True)
class User:
    """A verified Supabase end user (or the stand-in used when auth is off)."""

    id: str
    email: str | None = None
    role: str | None = None
    is_anonymous: bool = False

    @classmethod
    def from_claims(cls, claims: dict[str, Any]) -> "User":
        return cls(
            id=str(claims.get("sub") or ""),
            email=claims.get("email"),
            role=claims.get("role"),
        )


# Returned when Supabase isn't configured at all, so handlers can still read
# `user.id` without every one of them special-casing None.
ANONYMOUS = User(id="anonymous", role="anon", is_anonymous=True)


def auth_configured() -> bool:
    """True when we have enough config to actually verify a token."""
    return bool(settings.SUPABASE_JWT_SECRET or settings.SUPABASE_URL)


def _issuer() -> str | None:
    if not settings.SUPABASE_URL:
        return None
    return f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1"


@lru_cache(maxsize=1)
def _jwks_client() -> jwt.PyJWKClient:
    # PyJWKClient fetches and caches the key set, so this is one network call
    # per lifespan window rather than one per request.
    url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json"
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=3600)


def decode_token(token: str) -> dict[str, Any]:
    """Verify a Supabase access token and return its claims.

    Raises jwt.PyJWTError on any signature, expiry, audience or issuer problem.
    """
    options = {"require": ["exp", "sub"]}
    issuer = _issuer()

    if settings.SUPABASE_JWT_SECRET:
        # Legacy projects: symmetric shared secret.
        return jwt.decode(
            token,
            settings.SUPABASE_JWT_SECRET,
            algorithms=SYMMETRIC_ALGORITHMS,
            audience=SUPABASE_AUDIENCE,
            issuer=issuer,
            options=options,
        )

    # Current projects: asymmetric signing keys published as a JWKS.
    signing_key = _jwks_client().get_signing_key_from_jwt(token)
    return jwt.decode(
        token,
        signing_key.key,
        algorithms=ASYMMETRIC_ALGORITHMS,
        audience=SUPABASE_AUDIENCE,
        issuer=issuer,
        options=options,
    )


_bearer = HTTPBearer(auto_error=False, description="Supabase access token")


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> User | None:
    """Resolve the caller if they sent a valid token; otherwise None.

    Never raises — use it for endpoints that are public but want to know who
    is asking.
    """
    if not auth_configured() or credentials is None:
        return None
    try:
        return User.from_claims(decode_token(credentials.credentials))
    except jwt.PyJWTError:
        return None


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> User:
    """Require a signed-in Supabase user.

    When Supabase isn't configured this falls back to ANONYMOUS so the project
    still runs locally without a Supabase account (matching how GROQ_API_KEY
    degrades to the heuristic scorer). Set AUTH_REQUIRED=true to turn that
    fallback into a hard failure for a real deployment.
    """
    if not auth_configured():
        if settings.AUTH_REQUIRED:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="AUTH_REQUIRED is set but SUPABASE_URL / SUPABASE_JWT_SECRET are missing.",
            )
        return ANONYMOUS

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in to run a live analysis.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        claims = decode_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        logger.info("Rejected Supabase token: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session is invalid or has expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if not claims.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token is missing a subject claim.",
        )

    return User.from_claims(claims)


def describe_auth() -> str:
    """One-line summary of the auth posture, for the startup log."""
    if not auth_configured():
        return "DISABLED (no SUPABASE_URL/SUPABASE_JWT_SECRET) - gated endpoints are OPEN"
    mode = "HS256 shared secret" if settings.SUPABASE_JWT_SECRET else "JWKS asymmetric keys"
    return f"ENABLED via {mode} ({_issuer()})"
