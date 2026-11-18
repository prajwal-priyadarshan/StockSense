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


def test_the_audit_trail_is_visible_to_its_owner_only_and_pages_by_cursor(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    app = create_app(_State(logins["tenantsvc"]), jwt_secret=SECRET)  # type: ignore[arg-type]
    with TestClient(app) as client:
        owner = client.post(
            "/v1/auth/register",
            json={"email": "audit-owner@example.com", "password": PASSWORD, "workspace_name": "A"},
        ).json()
        other = client.post(
            "/v1/auth/register",
            json={"email": "audit-other@example.com", "password": PASSWORD, "workspace_name": "B"},
        ).json()
        client.post(
            "/v1/auth/register", json={"email": "audit-member@example.com", "password": PASSWORD}
        )
        client.post(
            "/v1/tenant/members",
            json={"email": "audit-member@example.com", "role": "viewer"},
            headers=_bearer(owner["access_token"]),
        )
        page = client.get("/v1/tenant/audit?limit=1", headers=_bearer(owner["access_token"]))
        assert page.status_code == 200, page.text
        first = page.json()
        assert len(first["entries"]) == 1 and first["next_cursor"] is not None
        second = client.get(
            f"/v1/tenant/audit?limit=50&before={first['next_cursor']}",
            headers=_bearer(owner["access_token"]),
        ).json()
        assert second["entries"] and second["next_cursor"] is None
        assert all(e["audit_id"] < first["next_cursor"] for e in second["entries"])
        # The other workspace's owner sees none of it, and never an id from this one's chain.
        theirs = client.get("/v1/tenant/audit", headers=_bearer(other["access_token"])).json()
        mine = {e["audit_id"] for e in first["entries"] + second["entries"]}
        assert mine.isdisjoint({e["audit_id"] for e in theirs["entries"]})
        # A member who is not an owner is refused.
        member = client.post(
            "/v1/auth/session", json={"email": "audit-member@example.com", "password": PASSWORD}
        )
        switched = client.post(
            f"/v1/me/tenants/{owner['tenant_id']}/token",
            headers=_bearer(member.json()["access_token"]),
        )
        assert switched.status_code == 201 or switched.status_code == 200
        denied = client.get("/v1/tenant/audit", headers=_bearer(switched.json()["access_token"]))
        assert denied.status_code == 403


def test_export_connections_and_deletion_over_http_and_a_deleted_workspace_is_locked_out(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    from stocksense_gateway import auth

    app = create_app(_State(logins["tenantsvc"]), jwt_secret=SECRET)  # type: ignore[arg-type]
    with TestClient(app) as client:
        reg = client.post(
            "/v1/auth/register",
            json={
                "email": "lifecycle@example.com",
                "password": PASSWORD,
                "workspace_name": "Gone Soon",
            },
        ).json()
        h = lambda: {**_bearer(reg["access_token"]), "Idempotency-Key": str(uuid.uuid4())}  # noqa: E731

        assert client.get("/v1/tenant/broker-connections", headers=h()).json() == []
        added = client.post(
            "/v1/tenant/broker-connections",
            json={"provider": "angelone", "credentials": "top-secret-value"},
            headers=h(),
        )
        assert added.status_code == 201 and "top-secret-value" not in added.text
        listed = client.get("/v1/tenant/broker-connections", headers=h()).json()
        assert listed[0]["active"] and "top-secret-value" not in str(listed)

        exported = client.post("/v1/tenant/export", headers=h())
        assert exported.status_code == 200 and "app.watchlists" in exported.json()["tables"]
        assert "top-secret-value" not in exported.text

        gone = client.delete(
            f"/v1/tenant/broker-connections/{added.json()['connection_id']}", headers=h()
        )
        assert gone.status_code == 204

        wrong = client.post("/v1/tenant/delete", json={"confirm_name": "nope"}, headers=h())
        assert wrong.status_code == 422
        right = client.post("/v1/tenant/delete", json={"confirm_name": "Gone Soon"}, headers=h())
        assert right.status_code == 202 and right.json()["status"] == "pending_deletion"

        auth._status_cache.clear()  # let the 30 second status cache lapse
        locked = client.get("/v1/me", headers=h())
        assert locked.status_code == 403 and "pending deletion" in locked.json()["detail"]
        auth._status_cache.clear()
