"""RFC 7807 errors, security headers, body cap and Idempotency-Key replay (A-74, A-75, A-76)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import BaseModel
from stocksense_gateway.hardening import IDEMPOTENCY_HEADER, MAX_BODY_BYTES, install_hardening


class _MemoryStore:
    """What `RedisClient` offers, in a dict."""

    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self.data.get(key)

    async def set_if_absent(self, key: str, value: str, ttl_seconds: int) -> bool:
        if key in self.data:
            return False
        self.data[key] = value
        return True

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        self.data[key] = value

    async def delete(self, key: str) -> None:
        self.data.pop(key, None)


class _State:
    def __init__(self, redis: object) -> None:
        self.redis = redis


class _Item(BaseModel):
    name: str


def _app(store: object | None = None) -> tuple[FastAPI, list[str]]:
    app = FastAPI()
    calls: list[str] = []
    router = APIRouter()

    @router.post("/v1/things", status_code=201)
    async def create(item: _Item) -> dict[str, str]:
        calls.append(item.name)
        return {"made": item.name}

    @router.get("/v1/boom")
    async def boom() -> None:
        raise RuntimeError("secret table name tenant_x.accounts")

    @router.post("/v1/auth/login")
    async def login() -> dict[str, str]:
        return {"ok": "yes"}

    app.include_router(router)
    app.state.app_state = _State(store if store is not None else _MemoryStore())
    install_hardening(app)
    return app, calls


AUTH = {"Authorization": "Bearer token-a"}


def _key() -> dict[str, str]:
    return {**AUTH, IDEMPOTENCY_HEADER: str(uuid.uuid4())}


def test_errors_are_problem_json_and_never_leak_the_exception() -> None:
    app, _ = _app()
    client = TestClient(app, raise_server_exceptions=False)
    missing = client.get("/v1/nope")
    assert missing.status_code == 404
    assert missing.headers["content-type"].startswith("application/problem+json")
    assert missing.json()["title"] == "Not found"
    assert isinstance(missing.json()["detail"], str)

    boom = client.get("/v1/boom")
    assert boom.status_code == 500
    assert "secret table" not in boom.text
    assert "request_id" in boom.json()


def test_validation_errors_name_the_field_and_keep_detail_a_string() -> None:
    app, _ = _app()
    response = TestClient(app).post("/v1/things", json={}, headers=_key())
    body = response.json()
    assert response.status_code == 422
    assert isinstance(body["detail"], str)
    assert body["errors"][0]["field"] == "name"


def test_security_headers_are_on_every_response() -> None:
    app, _ = _app()
    response = TestClient(app).get("/v1/nope")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_oversized_bodies_are_refused() -> None:
    app, calls = _app()
    big = "x" * (MAX_BODY_BYTES + 10)
    response = TestClient(app).post("/v1/things", json={"name": big}, headers=_key())
    assert response.status_code == 413
    assert response.headers["content-type"].startswith("application/problem+json")
    assert calls == []


def test_effectful_requests_need_an_idempotency_key() -> None:
    app, calls = _app()
    response = TestClient(app).post("/v1/things", json={"name": "a"}, headers=AUTH)
    assert response.status_code == 400
    assert response.json()["title"] == "Idempotency-Key required"
    assert calls == []


def test_login_and_reads_do_not_need_a_key() -> None:
    app, _ = _app()
    client = TestClient(app)
    assert client.post("/v1/auth/login").status_code == 200
    assert client.get("/v1/nope").status_code == 404  # reached the router, not the key check


def test_the_same_key_and_request_replays_without_doing_the_work_twice() -> None:
    app, calls = _app()
    client = TestClient(app)
    headers = _key()
    first = client.post("/v1/things", json={"name": "a"}, headers=headers)
    second = client.post("/v1/things", json={"name": "a"}, headers=headers)
    assert first.status_code == second.status_code == 201
    assert first.json() == second.json() == {"made": "a"}
    assert second.headers["idempotent-replayed"] == "true"
    assert calls == ["a"]


def test_the_same_key_with_a_different_request_is_refused() -> None:
    app, calls = _app()
    client = TestClient(app)
    headers = _key()
    client.post("/v1/things", json={"name": "a"}, headers=headers)
    other = client.post("/v1/things", json={"name": "b"}, headers=headers)
    assert other.status_code == 422
    assert other.json()["title"] == "Idempotency-Key reused"
    assert calls == ["a"]


def test_one_callers_key_never_replays_for_another() -> None:
    app, calls = _app()
    client = TestClient(app)
    key = str(uuid.uuid4())
    one = {"Authorization": "Bearer token-a", IDEMPOTENCY_HEADER: key}
    two = {"Authorization": "Bearer token-b", IDEMPOTENCY_HEADER: key}
    client.post("/v1/things", json={"name": "a"}, headers=one)
    again = client.post("/v1/things", json={"name": "a"}, headers=two)
    assert "idempotent-replayed" not in again.headers
    assert calls == ["a", "a"]


def test_a_store_outage_does_not_block_the_request() -> None:
    class Broken(_MemoryStore):
        async def set_if_absent(self, key: str, value: str, ttl_seconds: int) -> bool:
            raise ConnectionError("redis down")

    app, calls = _app(Broken())
    response = TestClient(app).post("/v1/things", json={"name": "a"}, headers=_key())
    assert response.status_code == 201
    assert calls == ["a"]


def test_rate_limit_returns_429_with_retry_after() -> None:
    from datetime import UTC, datetime

    from fastapi import Depends
    from stocksense_gateway.auth import enforce_rate_limit
    from stocksense_quotas import QuotaService
    from stocksense_tenancy import Role, TenantContext

    class Counter:
        values: dict[str, int] = {}

        async def incr(self, key: str, ttl_seconds: int) -> int:
            Counter.values[key] = Counter.values.get(key, 0) + 1
            return Counter.values[key]

    ctx = TenantContext(uuid.uuid4(), uuid.uuid4(), Role.OWNER, quotas={"api_requests": 2})
    app = FastAPI()

    def set_ctx(request: Request) -> None:
        request.state.ctx = ctx

    @app.get("/v1/ping", dependencies=[Depends(set_ctx), Depends(enforce_rate_limit)])
    async def ping() -> dict[str, str]:
        return {"ok": "1"}

    class Clock:
        def now(self) -> datetime:
            return datetime.now(UTC)

    state = _State(_MemoryStore())
    state.quota = QuotaService(Counter(), Clock().now)  # type: ignore[attr-defined]
    state.clock = Clock()  # type: ignore[attr-defined]
    app.state.app_state = state
    install_hardening(app)
    client = TestClient(app)
    assert client.get("/v1/ping").status_code == 200
    assert client.get("/v1/ping").status_code == 200
    blocked = client.get("/v1/ping")
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) >= 1
    assert blocked.json()["title"] == "Too many requests"
