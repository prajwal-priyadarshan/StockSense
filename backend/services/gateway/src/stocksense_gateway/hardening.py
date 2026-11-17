"""HTTP hardening for the gateway (REMAINING-WORK A-74, A-75, A-76).

* RFC 7807 problem responses for every error, with no stack trace and no exception text for
  unexpected failures (the request id is returned so a log line can be found instead).
* Security headers on every response, and a hard cap on request body size.
* `Idempotency-Key` required on every effectful request, with replay: the same key and the same
  request returns the stored response instead of doing the work twice; the same key with a
  different request is refused.

Idempotency is scoped to the caller's credential (a hash of the bearer token), so one tenant's key
can never replay another tenant's response.
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from typing import Any, Protocol

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

PROBLEM_JSON = "application/problem+json"
MAX_BODY_BYTES = 1_048_576  # 1 MiB; no endpoint takes a larger body
IDEMPOTENCY_HEADER = "Idempotency-Key"
IDEMPOTENCY_TTL_SECONDS = 24 * 3600
IN_FLIGHT_TTL_SECONDS = 60
MAX_KEY_LENGTH = 255
_EFFECTFUL = frozenset({"POST", "PUT", "PATCH", "DELETE"})
# Sign-in and sign-up have no bearer token to scope a key to, and are not retried blindly.
_EXEMPT_PATHS = frozenset(
    {
        "/v1/auth/login",
        "/v1/auth/register",
        "/v1/auth/session",
        "/v1/auth/refresh",
        "/v1/auth/logout",
    }
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-site",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    "Cache-Control": "no-store",
}


def problem(
    status: int,
    title: str,
    detail: str,
    *,
    instance: str | None = None,
    headers: dict[str, str] | None = None,
    **extra: Any,
) -> JSONResponse:
    """An RFC 7807 response. `detail` stays a plain string, which the web client already reads."""
    body: dict[str, Any] = {
        "type": "about:blank",
        "title": title,
        "status": status,
        "detail": detail,
        **extra,
    }
    if instance is not None:
        body["instance"] = instance
    return JSONResponse(body, status_code=status, media_type=PROBLEM_JSON, headers=headers)


def _request_id(request: Request) -> str:
    existing = getattr(request.state, "request_id", None)
    return str(existing) if existing else uuid.uuid4().hex


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> Response:
        title = _TITLES.get(exc.status_code, "Request failed")
        detail = exc.detail if isinstance(exc.detail, str) else title
        return problem(
            exc.status_code,
            title,
            detail,
            instance=request.url.path,
            headers=dict(exc.headers) if exc.headers else None,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> Response:
        errors = [
            {"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]}
            for e in exc.errors()
        ]
        summary = "; ".join(f"{e['field'] or 'request'}: {e['message']}" for e in errors)
        return problem(
            422,
            "Invalid request",
            summary or "invalid request",
            instance=request.url.path,
            errors=errors,
        )

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> Response:
        request_id = _request_id(request)
        logger.error(
            "unhandled_error",
            exc_info=exc,
            extra={"request_id": request_id, "path": request.url.path},
        )
        # Never echo the exception: it can carry SQL, file paths or another tenant's identifiers.
        return problem(
            500,
            "Internal error",
            "something went wrong on our side",
            instance=request.url.path,
            request_id=request_id,
        )


_TITLES = {
    400: "Bad request",
    401: "Not authenticated",
    403: "Forbidden",
    404: "Not found",
    405: "Method not allowed",
    409: "Conflict",
    413: "Payload too large",
    422: "Invalid request",
    429: "Too many requests",
    503: "Service unavailable",
}


class SecurityHeadersMiddleware:
    """Adds the fixed security headers to every HTTP response (pure ASGI, so streams are safe)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                present = {k.lower() for k, _ in message["headers"]}
                headers = list(message["headers"])
                for name, value in SECURITY_HEADERS.items():
                    if name.lower() not in present:
                        headers.append((name.lower().encode(), value.encode()))
                if scope.get("scheme") == "https" and b"strict-transport-security" not in present:
                    headers.append((b"strict-transport-security", b"max-age=31536000"))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


class BodyLimitMiddleware:
    """Refuses request bodies over `max_bytes`, whether declared or streamed without a length."""

    def __init__(self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = dict(scope["headers"]).get(b"content-length")
        too_big = problem(
            413, "Payload too large", f"the body may be at most {self.max_bytes} bytes"
        )
        if declared is not None and declared.isdigit() and int(declared) > self.max_bytes:
            await too_big(scope, receive, send)
            return

        seen = 0
        exceeded = False

        async def limited_receive() -> Message:
            nonlocal seen, exceeded
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > self.max_bytes:
                    exceeded = True
                    return {"type": "http.request", "body": b"", "more_body": False}
            return message

        responded = False

        async def guarded_send(message: Message) -> None:
            nonlocal responded
            if exceeded and not responded:
                responded = True
                await too_big(scope, receive, send)
                return
            if not exceeded:
                await send(message)

        await self.app(scope, limited_receive, guarded_send)


class IdempotencyStore(Protocol):
    async def get(self, key: str) -> str | None: ...
    async def set_if_absent(self, key: str, value: str, ttl_seconds: int) -> bool: ...
    async def set(self, key: str, value: str, ttl_seconds: int) -> None: ...
    async def delete(self, key: str) -> None: ...


class IdempotencyMiddleware(BaseHTTPMiddleware):
    """Requires `Idempotency-Key` on authenticated effectful requests and replays repeats.

    A store outage never blocks a request: the header is still required, but the replay guarantee
    is skipped (and logged), because refusing to serve is worse than a rare double submit that the
    workflow layer also guards against.
    """

    def _store(self, request: Request) -> IdempotencyStore | None:
        state = getattr(request.app.state, "app_state", None)
        redis = getattr(state, "redis", None)
        if redis is None or not hasattr(redis, "set_if_absent"):
            return None
        return redis  # type: ignore[no-any-return]

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if (
            request.method not in _EFFECTFUL
            or request.url.path in _EXEMPT_PATHS
            or not request.url.path.startswith("/v1/")
        ):
            return await call_next(request)
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return await call_next(request)  # the auth dependency answers with a 401

        key = request.headers.get(IDEMPOTENCY_HEADER, "").strip()
        if not key or len(key) > MAX_KEY_LENGTH:
            return problem(
                400,
                "Idempotency-Key required",
                f"send a unique {IDEMPOTENCY_HEADER} header (at most {MAX_KEY_LENGTH} characters) "
                "on every request that changes data",
                instance=request.url.path,
            )

        store = self._store(request)
        if store is None:
            return await call_next(request)

        body = await request.body()
        fingerprint = hashlib.sha256(
            request.method.encode() + b"\0" + request.url.path.encode() + b"\0" + body
        ).hexdigest()
        scope_hash = hashlib.sha256(auth.encode()).hexdigest()[:32]
        redis_key = f"idem:http:{scope_hash}:{hashlib.sha256(key.encode()).hexdigest()}"

        try:
            claimed = await store.set_if_absent(
                redis_key,
                json.dumps({"fingerprint": fingerprint, "state": "in_flight"}),
                IN_FLIGHT_TTL_SECONDS,
            )
            if not claimed:
                return await self._replay(store, redis_key, fingerprint, request)
        except Exception:  # noqa: BLE001 - see the class docstring
            logger.warning("idempotency_store_unavailable", exc_info=True)
            return await call_next(request)

        response = await call_next(request)
        await self._remember(store, redis_key, fingerprint, response)
        return response

    async def _replay(
        self, store: IdempotencyStore, redis_key: str, fingerprint: str, request: Request
    ) -> Response:
        raw = await store.get(redis_key)
        if raw is None:  # expired between the claim and the read: treat the repeat as new
            return problem(409, "Conflict", "retry the request", instance=request.url.path)
        saved = json.loads(raw)
        if saved["fingerprint"] != fingerprint:
            return problem(
                422,
                "Idempotency-Key reused",
                f"this {IDEMPOTENCY_HEADER} was already used for a different request",
                instance=request.url.path,
            )
        if saved["state"] == "in_flight":
            return problem(
                409,
                "Request in progress",
                "a request with this key is still being processed",
                instance=request.url.path,
                headers={"Retry-After": "1"},
            )
        return Response(
            content=saved["body"].encode(),
            status_code=saved["status"],
            media_type=saved["content_type"],
            headers={"Idempotent-Replayed": "true"},
        )

    async def _remember(
        self,
        store: IdempotencyStore,
        redis_key: str,
        fingerprint: str,
        response: Response,
    ) -> None:
        content_type = response.headers.get("content-type", "")
        try:
            # Server errors and streams are not stored: a retry should run again.
            if response.status_code >= 500 or content_type.startswith("text/event-stream"):
                await store.delete(redis_key)
                return
            chunks = [chunk async for chunk in response.body_iterator]  # type: ignore[attr-defined]
            body = b"".join(c if isinstance(c, bytes) else str(c).encode() for c in chunks)
            await store.set(
                redis_key,
                json.dumps(
                    {
                        "fingerprint": fingerprint,
                        "state": "done",
                        "status": response.status_code,
                        "content_type": content_type or "application/json",
                        "body": body.decode(),
                    }
                ),
                IDEMPOTENCY_TTL_SECONDS,
            )
            response.body_iterator = _replayed(body)  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            logger.warning("idempotency_store_unavailable", exc_info=True)


async def _replayed(body: bytes) -> Any:
    yield body


def install_hardening(app: FastAPI) -> None:
    """Order matters: the last middleware added is the outermost. Security headers wrap
    everything (including 413 and error responses); the body cap runs before any parsing."""
    install_error_handlers(app)
    app.add_middleware(IdempotencyMiddleware)
    app.add_middleware(BodyLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
