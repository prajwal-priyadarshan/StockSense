"""The account routes through the real gateway app, backed by the real tenant service and Postgres
(REMAINING-WORK A-34, K-01, K-02): register, log in, refresh, switch workspace, manage members."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi.testclient import TestClient
from stocksense_data_access import PostgresPool
from stocksense_gateway.main import create_app
from stocksense_security import generate_master_key
from stocksense_tenant import TenantService

SECRET = "a-signing-secret-that-is-long-enough-1234"
PASSWORD = "correct-horse-battery"


class _Clock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class _State:
    """Only what the account routes read; the other routers are never called here."""

    def __init__(self, dsn: str) -> None:
        self.clock = _Clock()
        self.pool = PostgresPool(dsn, min_size=1, max_size=4)
        self.tenant_service = TenantService.from_secrets(
            self.pool,
            master_key_b64=generate_master_key(),
            signing_secret=SECRET,
            clock=self.clock,  # type: ignore[arg-type]
        )

    async def start(self) -> None:
        await self.pool.open()

    async def stop(self) -> None:
        await self.pool.close()

    async def readiness_checks(self) -> dict[str, Any]:
        return {}


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid.uuid4())}


def test_register_login_refresh_and_members_over_http(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    app = create_app(_State(logins["tenantsvc"]), jwt_secret=SECRET)  # type: ignore[arg-type]
    with TestClient(app) as client:
        reg = client.post(
            "/v1/auth/register",
            json={"email": "Owner@Example.com", "password": PASSWORD, "workspace_name": "Acme"},
        )
        assert reg.status_code == 201, reg.text
        owner = reg.json()
        assert owner["role"] == "owner"

        me = client.get("/v1/me", headers=_bearer(owner["access_token"])).json()
        assert me["tenant_id"] == owner["tenant_id"] and me["user_id"] == owner["user_id"]

        dup = client.post(
            "/v1/auth/register", json={"email": "owner@example.com", "password": PASSWORD}
        )
        assert dup.status_code == 409
        weak = client.post(
            "/v1/auth/register", json={"email": "x@example.com", "password": "short"}
        )
        assert weak.status_code == 422

        assert (
            client.post(
                "/v1/auth/session",
                json={"email": "owner@example.com", "password": "wrong-password-123"},
            ).status_code
            == 401
        )
        login = client.post(
            "/v1/auth/session", json={"email": "owner@example.com", "password": PASSWORD}
        )
        assert login.status_code == 200

        rotated = client.post(
            "/v1/auth/refresh", json={"refresh_token": login.json()["refresh_token"]}
        )
        assert rotated.status_code == 200
        replay = client.post(
            "/v1/auth/refresh", json={"refresh_token": login.json()["refresh_token"]}
        )
        assert replay.status_code == 401  # a retired token never works again

        # A second user, added as a member, can read members but cannot manage them.
        client.post("/v1/auth/register", json={"email": "viewer@example.com", "password": PASSWORD})
        added = client.post(
            "/v1/tenant/members",
            json={"email": "viewer@example.com", "role": "viewer"},
            headers=_bearer(owner["access_token"]),
        )
        assert added.status_code == 201, added.text
        viewer_id = added.json()["user_id"]
        viewer = client.post(
            "/v1/auth/session",
            json={
                "email": "viewer@example.com",
                "password": PASSWORD,
                "tenant_id": owner["tenant_id"],
            },
        ).json()
        assert viewer["role"] == "viewer"
        denied = client.post(
            "/v1/tenant/members",
            json={"email": "owner@example.com", "role": "trader"},
            headers=_bearer(viewer["access_token"]),
        )
        assert denied.status_code == 403
        assert (
            len(client.get("/v1/tenant/members", headers=_bearer(owner["access_token"])).json())
            == 2
        )

        # Switching to a workspace you do not belong to looks like a missing one.
        own_ws = client.get("/v1/me/tenants", headers=_bearer(viewer["access_token"])).json()
        assert {w["tenant_id"] for w in own_ws} >= {owner["tenant_id"]}
        other = client.post(
            "/v1/me/tenants/00000000-0000-0000-0000-0000000000aa/token",
            headers=_bearer(viewer["access_token"]),
        )
        assert other.status_code == 404

        removed = client.delete(
            f"/v1/tenant/members/{viewer_id}", headers=_bearer(owner["access_token"])
        )
        assert removed.status_code == 204

        assert client.get("/v1/me").status_code == 401
        out = client.post(
            "/v1/auth/logout", json={"refresh_token": rotated.json()["refresh_token"]}
        )
        assert out.status_code == 204
        assert (
            client.post(
                "/v1/auth/refresh", json={"refresh_token": rotated.json()["refresh_token"]}
            ).status_code
            == 401
        )
