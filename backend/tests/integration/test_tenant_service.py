"""The tenant service against real Postgres, as the real `stocksense_tenantsvc` login
(REMAINING-WORK A-33 to A-41, A-51, A-68)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import asyncpg
import pytest
from stocksense_clock import ReplayClock
from stocksense_data_access import PostgresPool
from stocksense_security import (
    DecryptionError,
    KeyCustodian,
    KeyRing,
    SealedCredential,
    TokenError,
    UnwrapEvent,
    generate_master_key,
    open_credential,
    verify_access_token,
)
from stocksense_tenancy import Role, TenantContext, with_tenant
from stocksense_tenant import (
    AuditLog,
    AuthenticationError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RecordedEvents,
    SuspendedError,
    TenantService,
    ValidationError,
)

from tests.integration.conftest import _admin, run

START = datetime(2026, 11, 17, 9, 0, tzinfo=UTC)
KEYS = KeyRing.from_secrets("a-signing-secret-that-is-long-enough-1234")
PASSWORD = "correct-horse-battery"
_counter = 0


def _email() -> str:
    global _counter
    _counter += 1
    return f"user{_counter}-{uuid.uuid4().hex[:6]}@example.com"


class World:
    """A service with a controllable clock, recorded events and recorded key unwraps."""

    def __init__(self, dsn: str) -> None:
        self.pool = PostgresPool(dsn, min_size=1, max_size=4)
        self.clock = ReplayClock(START)
        self.events = RecordedEvents()
        self.unwraps: list[UnwrapEvent] = []
        self.custodian = KeyCustodian.from_base64(
            generate_master_key(), on_unwrap=self.unwraps.append
        )
        self.svc = TenantService(
            self.pool, keys=KEYS, custodian=self.custodian, clock=self.clock, events=self.events
        )

    async def open(self) -> None:
        await self.pool.open()

    async def close(self) -> None:
        await self.pool.close()

    def ctx(
        self, user_id: uuid.UUID, tenant_id: uuid.UUID, role: Role = Role.OWNER
    ) -> TenantContext:
        return TenantContext(tenant_id=tenant_id, user_id=user_id, role=role)

    def claims(self, token: str):  # noqa: ANN201
        return verify_access_token(KEYS, token, now=self.clock.now())


def _with_world(logins: dict[str, str], fn):  # noqa: ANN001, ANN202
    async def go():  # noqa: ANN202
        world = World(logins["tenantsvc"])
        await world.open()
        try:
            return await fn(world)
        finally:
            await world.close()

    return run(go())


# --------------------------------------------------------------------------- registration


def test_registration_creates_everything_in_one_go_and_audits_it(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        email = _email()
        reg = await w.svc.register(email, PASSWORD, "Acme research")
        claims = w.claims(reg.tokens.access_token)
        assert (claims.sub, claims.tid, claims.role) == (reg.user_id, reg.tenant_id, "owner")

        async with w.pool.transaction() as conn:
            await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(reg.tenant_id))
            assert await conn.fetchval("SELECT role FROM tenant.members") == "owner"
            assert await conn.fetchval("SELECT count(*) FROM tenant.data_keys") == 1
            assert await conn.fetchval("SELECT count(*) FROM tenant.sessions") == 1
            assert await conn.fetchval("SELECT count(*) FROM app.watchlists") == 1
            assert await conn.fetchval("SELECT count(*) FROM app.settings") == 1
            actions = [
                r["action"]
                for r in await conn.fetch(
                    "SELECT action FROM platform.audit_log WHERE tenant_id = $1 ORDER BY audit_id",
                    reg.tenant_id,
                )
            ]
            assert await AuditLog().verify_chain(conn, reg.tenant_id) == []
            stored = await conn.fetchval(
                "SELECT password_hash FROM platform.users WHERE lower(email)=$1", email
            )
        assert actions == ["tenant.created", "user.registered"]
        assert stored.startswith("$argon2id$") and PASSWORD not in stored
        assert [e[0] for e in w.events.events] == ["tenant.created"]

    _with_world(logins, go)


def test_registration_rejects_bad_input_and_duplicates_without_leaving_rows(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        email = _email()
        await w.svc.register(email, PASSWORD)
        with pytest.raises(ConflictError):
            await w.svc.register(email.upper(), PASSWORD)  # case-insensitive
        for bad in ("not-an-email", "a@b", "", " " * 3, "x" * 300 + "@example.com"):
            with pytest.raises(ValidationError):
                await w.svc.register(bad, PASSWORD)
        with pytest.raises(ValidationError):
            await w.svc.register(_email(), "short")
        with pytest.raises(ValidationError):
            await w.svc.register(_email(), PASSWORD, "n" * 81)
        async with w.pool.transaction() as conn:
            dup = await conn.fetchval(
                "SELECT count(*) FROM platform.users WHERE lower(email)=$1", email
            )
        assert dup == 1

    _with_world(logins, go)


def test_a_failure_halfway_through_registration_leaves_nothing_behind(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    """A-68: kill it mid-registration (here: the key step fails) and no user, tenant, member or
    audit row survives. A partially created tenant is a support burden with no upside."""

    async def go(w: World) -> None:
        email = _email()
        async with w.pool.transaction() as conn:
            before = {
                "users": await conn.fetchval("SELECT count(*) FROM platform.users"),
                "tenants": await conn.fetchval("SELECT count(*) FROM platform.tenants"),
                "audit": await conn.fetchval("SELECT count(*) FROM platform.audit_log"),
            }

        class Boom(Exception):
            pass

        def explode(tenant_id: uuid.UUID):  # noqa: ANN202
            raise Boom

        w.custodian.new_tenant_key = explode  # type: ignore[method-assign]
        with pytest.raises(Boom):
            await w.svc.register(email, PASSWORD, "Doomed")
        async with w.pool.transaction() as conn:
            after = {
                "users": await conn.fetchval("SELECT count(*) FROM platform.users"),
                "tenants": await conn.fetchval("SELECT count(*) FROM platform.tenants"),
                "audit": await conn.fetchval("SELECT count(*) FROM platform.audit_log"),
            }
        assert after == before
        assert w.events.events == []  # nothing is announced for a rolled-back action

    _with_world(logins, go)


# --------------------------------------------------------------------------- login


def test_login_succeeds_fails_identically_and_audits_failures(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        email = _email()
        reg = await w.svc.register(email, PASSWORD)
        ok = await w.svc.login(email.upper(), PASSWORD)
        assert w.claims(ok.access_token).tid == reg.tenant_id

        messages = set()
        for bad_email, bad_pw in (
            (email, "wrong-password-12"),
            (_email(), PASSWORD),
            ("junk", PASSWORD),
        ):
            with pytest.raises(AuthenticationError) as exc:
                await w.svc.login(bad_email, bad_pw)
            messages.add(str(exc.value))
        assert len(messages) == 1  # wrong password, unknown email and bad email look the same

        async with w.pool.transaction() as conn:
            failed = await conn.fetchval(
                "SELECT count(*) FROM platform.audit_log WHERE action = 'auth.login_failed' "
                "AND tenant_id IS NULL"
            )
        assert failed >= 2  # wrong password and unknown email; a malformed one never hits lookup

    _with_world(logins, go)


def test_login_picks_only_a_workspace_the_user_belongs_to(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        email = _email()
        mine = await w.svc.register(email, PASSWORD)
        stranger = await w.svc.register(_email(), PASSWORD)
        with pytest.raises(AuthenticationError):  # asking for someone else's workspace
            await w.svc.login(email, PASSWORD, tenant_id=stranger.tenant_id)
        again = await w.svc.login(email, PASSWORD, tenant_id=mine.tenant_id)
        assert again.tenant_id == mine.tenant_id

    _with_world(logins, go)


# --------------------------------------------------------------------------- sessions


def test_refresh_rotates_and_reuse_of_a_retired_token_ends_every_session(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        reg = await w.svc.register(_email(), PASSWORD)
        first = reg.tokens.refresh_token
        w.clock.advance_to(START + timedelta(minutes=5))
        second = await w.svc.refresh(first)
        assert second.refresh_token != first and w.claims(second.access_token).tid == reg.tenant_id

        with pytest.raises(AuthenticationError):  # the retired token is presented again: stolen
            await w.svc.refresh(first)
        with pytest.raises(AuthenticationError):  # so the newer one was killed too
            await w.svc.refresh(second.refresh_token)
        async with w.pool.transaction() as conn:
            await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(reg.tenant_id))
            live = await conn.fetchval(
                "SELECT count(*) FROM tenant.sessions WHERE revoked_at IS NULL"
            )
            reuse = await conn.fetchval(
                "SELECT count(*) FROM platform.audit_log WHERE action='auth.refresh_reuse'"
            )
        assert live == 0 and reuse >= 1  # every replay of a retired token is logged

    _with_world(logins, go)


def test_refresh_rejects_expired_forged_and_logged_out_tokens(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        reg = await w.svc.register(_email(), PASSWORD)
        token = reg.tokens.refresh_token
        for junk in ("", "nonsense", f"{reg.tenant_id.hex}.rt_forged", "zz.zz"):
            with pytest.raises(AuthenticationError):
                await w.svc.refresh(junk)
        # a token for one tenant cannot be replayed against another tenant's id
        other = uuid.uuid4().hex
        with pytest.raises(AuthenticationError):
            await w.svc.refresh(f"{other}.{token.split('.', 1)[1]}")
        await w.svc.logout(token)
        with pytest.raises(AuthenticationError):
            await w.svc.refresh(token)
        fresh = await w.svc.login(_email_of(w, reg), PASSWORD) if False else None
        assert fresh is None
        w2 = await w.svc.register(_email(), PASSWORD)
        w.clock.advance_to(START + timedelta(days=31))
        with pytest.raises(AuthenticationError):
            await w.svc.refresh(w2.tokens.refresh_token)

    _with_world(logins, go)


def _email_of(w: World, reg):  # noqa: ANN001, ANN202
    return ""


def test_access_tokens_expire_by_the_injected_clock(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        reg = await w.svc.register(_email(), PASSWORD)
        w.clock.advance_to(START + timedelta(minutes=16))
        with pytest.raises(TokenError, match="expired"):
            w.claims(reg.tokens.access_token)

    _with_world(logins, go)


def test_switching_workspace_requires_membership(scratch_dsn: str, logins: dict[str, str]) -> None:
    async def go(w: World) -> None:
        a = await w.svc.register(_email(), PASSWORD)
        b = await w.svc.register(_email(), PASSWORD)
        second = await w.svc.create_workspace(a.user_id, "Second")
        assert second.tenant_id != a.tenant_id and second.role == "owner"
        names = {m.name for m in await w.svc.memberships(a.user_id)}
        assert "Second" in names and len(names) == 2
        switched = await w.svc.switch_tenant(a.user_id, a.tenant_id)
        assert w.claims(switched.access_token).tid == a.tenant_id
        with pytest.raises(AuthenticationError):
            await w.svc.switch_tenant(a.user_id, b.tenant_id)  # not a member of B
        assert [m.tenant_id for m in await w.svc.memberships(b.user_id)] == [b.tenant_id]

    _with_world(logins, go)


# --------------------------------------------------------------------------- members


def test_members_roles_and_the_last_owner_rule(scratch_dsn: str, logins: dict[str, str]) -> None:
    async def go(w: World) -> None:
        owner = await w.svc.register(_email(), PASSWORD)
        ctx = w.ctx(owner.user_id, owner.tenant_id)
        guest_email = _email()
        guest = await w.svc.register(guest_email, PASSWORD)

        added = await w.svc.add_member(ctx, guest_email, "viewer")
        assert added == guest.user_id
        with pytest.raises(ConflictError):
            await w.svc.add_member(ctx, guest_email, "viewer")
        with pytest.raises(NotFoundError):
            await w.svc.add_member(ctx, _email(), "viewer")  # no account yet
        with pytest.raises(ValidationError):
            await w.svc.add_member(ctx, guest_email, "emperor")
        with pytest.raises(ForbiddenError):  # a viewer cannot manage members
            await w.svc.add_member(
                w.ctx(guest.user_id, owner.tenant_id, Role.VIEWER), _email(), "viewer"
            )

        # the guest now sees the workspace, with the role they were given
        tokens = await w.svc.switch_tenant(guest.user_id, owner.tenant_id)
        assert tokens.role == "viewer"
        await w.svc.change_role(ctx, guest.user_id, "trader")
        with pytest.raises(AuthenticationError):  # their old session was revoked on the change
            await w.svc.refresh(tokens.refresh_token)
        assert (await w.svc.switch_tenant(guest.user_id, owner.tenant_id)).role == "trader"

        with pytest.raises(ConflictError):  # the only owner cannot demote or remove themselves
            await w.svc.change_role(ctx, owner.user_id, "member")
        with pytest.raises(ConflictError):
            await w.svc.remove_member(ctx, owner.user_id)

        await w.svc.remove_member(ctx, guest.user_id)
        with pytest.raises(AuthenticationError):  # removed: cannot enter again
            await w.svc.switch_tenant(guest.user_id, owner.tenant_id)
        assert [m["role"] for m in await w.svc.list_members(ctx)] == ["owner"]

        async with w.pool.transaction() as conn:
            await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(owner.tenant_id))
            actions = [
                r["action"]
                for r in await conn.fetch(
                    "SELECT action FROM platform.audit_log WHERE tenant_id = $1 ORDER BY audit_id",
                    owner.tenant_id,
                )
            ]
            assert await AuditLog().verify_chain(conn, owner.tenant_id) == []
        assert {"member.added", "member.role_changed", "member.removed"} <= set(actions)
        assert [e[0] for e in w.events.events].count("member.changed") == 3

    _with_world(logins, go)


# --------------------------------------------------------------------------- broker connections


def test_broker_credentials_are_encrypted_per_tenant_and_the_disconnect_wipes_them(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        a = await w.svc.register(_email(), PASSWORD)
        b = await w.svc.register(_email(), PASSWORD)
        ctx_a, ctx_b = w.ctx(a.user_id, a.tenant_id), w.ctx(b.user_id, b.tenant_id)
        secret = '{"api_key": "AAA-very-secret", "totp": "JBSWY3DPEHPK3PXP"}'

        conn_id = await w.svc.connect_broker(ctx_a, "angelone", secret)
        async with w.pool.transaction() as conn:
            await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(a.tenant_id))
            stored = bytes(await conn.fetchval("SELECT ciphertext FROM tenant.broker_connections"))
        assert b"AAA-very-secret" not in stored and secret.encode() not in stored

        w.unwraps.clear()
        assert (
            await w.svc.read_broker_credentials(ctx_a, conn_id, reason="sync portfolio") == secret
        )
        assert [u.reason for u in w.unwraps] == ["sync portfolio"]  # every use is reported

        with pytest.raises(NotFoundError):  # tenant B cannot see or use A's connection
            await w.svc.read_broker_credentials(ctx_b, conn_id, reason="peek")
        with pytest.raises(NotFoundError):
            await w.svc.disconnect_broker(ctx_b, conn_id)
        with pytest.raises(ForbiddenError):
            await w.svc.connect_broker(w.ctx(b.user_id, b.tenant_id, Role.VIEWER), "angelone", "x")

        # copying A's ciphertext into B's row does not let B (or anyone) read it
        b_conn = await w.svc.connect_broker(ctx_b, "angelone", "b-own-secret")
        async with w.pool.transaction() as conn:
            await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(b.tenant_id))
            await conn.execute(
                "UPDATE tenant.broker_connections SET ciphertext = $2 WHERE connection_id = $1",
                b_conn, stored,
            )  # fmt: skip
        with pytest.raises(DecryptionError):
            await w.svc.read_broker_credentials(ctx_b, b_conn, reason="forged copy")

        await w.svc.disconnect_broker(ctx_a, conn_id)
        async with w.pool.transaction() as conn:
            await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(a.tenant_id))
            row = await conn.fetchrow(
                "SELECT ciphertext, disconnected_at FROM tenant.broker_connections"
            )
        assert bytes(row["ciphertext"]) == b"" and row["disconnected_at"] is not None
        with pytest.raises(NotFoundError):
            await w.svc.read_broker_credentials(ctx_a, conn_id, reason="after disconnect")
        kinds = [e[0] for e in w.events.events]
        assert "broker.connected" in kinds and "broker.disconnected" in kinds

    _with_world(logins, go)


def test_a_stored_credential_cannot_be_opened_with_another_tenants_key(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        a = await w.svc.register(_email(), PASSWORD)
        b = await w.svc.register(_email(), PASSWORD)
        conn_id = await w.svc.connect_broker(w.ctx(a.user_id, a.tenant_id), "angelone", "secret-a")
        async with w.pool.transaction() as conn:
            await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(a.tenant_id))
            row = await conn.fetchrow(
                "SELECT ciphertext, key_version FROM tenant.broker_connections "
                "WHERE connection_id=$1",
                conn_id,
            )
            await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(b.tenant_id))
            wrapped = await conn.fetchrow("SELECT key_version, wrapped_key FROM tenant.data_keys")
        from stocksense_security import WrappedKey

        b_key = w.custodian.unwrap(
            b.tenant_id,
            WrappedKey(wrapped["key_version"], bytes(wrapped["wrapped_key"])),
            reason="attack",
        )
        with pytest.raises(DecryptionError):
            open_credential(
                b_key, a.tenant_id, SealedCredential(row["key_version"], bytes(row["ciphertext"])),
                purpose="broker:angelone",
            )  # fmt: skip

    _with_world(logins, go)


# --------------------------------------------------------------------------- suspension


def test_suspension_is_platform_only_ends_sessions_and_blocks_login(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        email = _email()
        reg = await w.svc.register(email, PASSWORD)
        admin = TenantContext(
            tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role=Role.PLATFORM_ADMIN
        )

        with pytest.raises(ForbiddenError):
            await w.svc.set_suspended(w.ctx(reg.user_id, reg.tenant_id), reg.tenant_id, True, "x")
        with pytest.raises(ValidationError):
            await w.svc.set_suspended(admin, reg.tenant_id, True, "  ")

        await w.svc.set_suspended(admin, reg.tenant_id, True, "payment dispute")
        with pytest.raises(SuspendedError):
            await w.svc.login(email, PASSWORD)
        with pytest.raises(AuthenticationError):  # the open session is gone
            await w.svc.refresh(reg.tokens.refresh_token)

        await w.svc.set_suspended(admin, reg.tenant_id, False, "")
        assert (await w.svc.login(email, PASSWORD)).tenant_id == reg.tenant_id

        async with w.pool.transaction() as conn:
            await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(reg.tenant_id))
            tenant_chain = [
                r["action"]
                for r in await conn.fetch(
                    "SELECT action FROM platform.audit_log WHERE tenant_id = $1 ORDER BY audit_id",
                    reg.tenant_id,
                )
            ]
            ok_tenant = await AuditLog().verify_chain(conn, reg.tenant_id)
            ok_platform = await AuditLog().verify_chain(conn, None)
        assert "tenant.suspended" in tenant_chain and "tenant.unsuspended" in tenant_chain
        assert ok_tenant == [] and ok_platform == []

    _with_world(logins, go)


def test_no_row_of_one_tenant_is_readable_through_the_service_pool_without_a_tenant_context(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        await w.svc.register(_email(), PASSWORD)
        async with w.pool.connection() as conn:
            with pytest.raises(
                (
                    asyncpg.exceptions.UndefinedObjectError,
                    asyncpg.exceptions.InvalidTextRepresentationError,
                )
            ):
                await conn.fetchval("SELECT count(*) FROM tenant.sessions")

    _with_world(logins, go)


def test_service_unit_helpers_do_not_import_rls_bypassing_roles(scratch_dsn: str) -> None:
    async def check(conn: asyncpg.Connection) -> None:
        r = await conn.fetchrow(
            "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = 'stocksense_tenantsvc'"
        )
        assert r is not None and not r["rolsuper"] and not r["rolbypassrls"]

    run(_admin(scratch_dsn, check))


_ = with_tenant


# --------------------------------------------------------------------------- export and deletion


def test_export_contains_the_workspaces_data_never_credentials_or_other_tenants(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        mine = await w.svc.register(_email(), PASSWORD, "Mine")
        other = await w.svc.register(_email(), PASSWORD, "Theirs")
        ctx = w.ctx(mine.user_id, mine.tenant_id)
        await w.svc.connect_broker(ctx, "angelone", "super-secret-credential")
        await w.svc.connect_broker(
            w.ctx(other.user_id, other.tenant_id), "angelone", "other-secret"
        )

        with pytest.raises(ForbiddenError):
            await w.svc.export_tenant(w.ctx(mine.user_id, mine.tenant_id, Role.VIEWER))
        data = await w.svc.export_tenant(ctx)

        assert data["tenant_id"] == str(mine.tenant_id)
        assert "app.watchlists" in data["tables"] and data["members"][0]["role"] == "owner"
        assert data["broker_connections"][0]["provider"] == "angelone"
        text = str(data)
        assert "super-secret-credential" not in text and "other-secret" not in text
        assert str(other.tenant_id) not in text  # nothing of the other workspace
        assert any(a["action"] == "broker.connected" for a in data["audit"])
        again = await w.svc.export_tenant(ctx)
        assert any(
            a["action"] == "tenant.exported" for a in again["audit"]
        )  # the export is audited

    _with_world(logins, go)


def test_deletion_needs_the_typed_name_then_the_retention_window_then_leaves_nothing(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        email = _email()
        reg = await w.svc.register(email, PASSWORD, "Doomed Workspace")
        ctx = w.ctx(reg.user_id, reg.tenant_id)
        await w.svc.connect_broker(ctx, "angelone", "secret")
        admin = TenantContext(
            tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role=Role.PLATFORM_ADMIN
        )

        with pytest.raises(ValidationError):
            await w.svc.request_deletion(ctx, confirm_name="wrong name")
        with pytest.raises(NotFoundError):  # not pending yet
            await w.svc.purge_tenant(admin, reg.tenant_id)

        await w.svc.request_deletion(ctx, confirm_name="Doomed Workspace")
        assert await w.svc.tenant_status(reg.tenant_id) == "pending_deletion"
        with pytest.raises(AuthenticationError):  # the session ended at once
            await w.svc.refresh(reg.tokens.refresh_token)
        with pytest.raises(ForbiddenError):  # the owner cannot purge
            await w.svc.purge_tenant(ctx, reg.tenant_id)
        with pytest.raises(ValidationError):  # too early
            await w.svc.purge_tenant(admin, reg.tenant_id)

        w.clock.advance_to(START + timedelta(days=31))
        result = await w.svc.purge_tenant(admin, reg.tenant_id)
        assert result == {"rows_remaining": 0}
        assert await w.svc.tenant_status(reg.tenant_id) == "deleted"

        async with w.pool.transaction() as conn:
            await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(reg.tenant_id))
            for table in ("app.watchlists", "tenant.members", "tenant.broker_connections"):
                assert await conn.fetchval(f"SELECT count(*) FROM {table}") == 0
            assert (
                await conn.fetchval(
                    "SELECT count(*) FROM tenant.data_keys WHERE wrapped_key IS NOT NULL"
                )
                == 0
            )  # the key is destroyed, so any backup copy is unreadable
            assert await AuditLog().verify_chain(conn, reg.tenant_id) == []  # the record remains

    _with_world(logins, go)


# --------------------------------------------------------------------------- support sessions


def test_a_support_session_needs_the_owners_approval_expires_and_is_read_only(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        owner = await w.svc.register(_email(), PASSWORD, "Needs Help")
        owner_ctx = w.ctx(owner.user_id, owner.tenant_id)
        staff = TenantContext(
            tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role=Role.PLATFORM_SUPPORT
        )
        async with w.pool.transaction() as conn:  # staff need a user row for the foreign key
            await conn.execute(
                "INSERT INTO platform.users (user_id, email, platform_role) VALUES ($1, $2, $3)",
                staff.user_id, f"staff-{uuid.uuid4().hex[:6]}@example.com", "platform_support",
            )  # fmt: skip

        with pytest.raises(ForbiddenError):  # an ordinary owner cannot open a session on others
            await w.svc.request_support_session(owner_ctx, owner.tenant_id, "x")
        with pytest.raises(ValidationError):
            await w.svc.request_support_session(staff, owner.tenant_id, "  ")

        session = await w.svc.request_support_session(staff, owner.tenant_id, "investigating a bug")
        with pytest.raises(ForbiddenError):  # no token before the owner approves
            await w.svc.support_token(staff, session)
        pending = await w.svc.list_support_sessions(owner_ctx)
        assert pending[0]["status"] == "pending"  # the workspace sees the request

        with pytest.raises(ValidationError):  # at most four hours
            await w.svc.approve_support_session(owner_ctx, session, minutes=500)
        with pytest.raises(ForbiddenError):  # only an owner approves
            await w.svc.approve_support_session(
                w.ctx(owner.user_id, owner.tenant_id, Role.VIEWER), session
            )
        expires = await w.svc.approve_support_session(owner_ctx, session, minutes=30)
        assert expires == START + timedelta(minutes=30)

        token = await w.svc.support_token(staff, session)
        claims = w.claims(token)
        assert (claims.role, claims.scope, claims.tid) == (
            "platform_support",
            "read_only",
            owner.tenant_id,
        )
        ctx = TenantContext(claims.tid, claims.sub, Role.PLATFORM_SUPPORT)
        assert not ctx.can_write() and not ctx.can_trade()  # read-only by construction

        w.clock.advance_to(START + timedelta(minutes=31))  # the session lapses
        with pytest.raises(ForbiddenError):
            await w.svc.support_token(staff, session)
        assert (await w.svc.list_support_sessions(owner_ctx))[0]["status"] == "expired"

        async with w.pool.transaction() as conn:
            await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(owner.tenant_id))
            actions = [
                r["action"]
                for r in await conn.fetch(
                    "SELECT action FROM platform.audit_log WHERE tenant_id = $1 "
                    "AND action LIKE 'support_session.%' ORDER BY audit_id",
                    owner.tenant_id,
                )
            ]
            assert await AuditLog().verify_chain(conn, owner.tenant_id) == []
        assert actions == [
            "support_session.requested", "support_session.approved", "support_session.accessed",
        ]  # fmt: skip

    _with_world(logins, go)


def test_either_side_can_end_a_session_and_nobody_else(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        owner = await w.svc.register(_email(), PASSWORD, "Ends It")
        stranger = await w.svc.register(_email(), PASSWORD, "Someone Else")
        staff = TenantContext(
            tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role=Role.PLATFORM_SUPPORT
        )
        async with w.pool.transaction() as conn:
            await conn.execute(
                "INSERT INTO platform.users (user_id, email, platform_role) VALUES ($1, $2, $3)",
                staff.user_id, f"staff-{uuid.uuid4().hex[:6]}@example.com", "platform_support",
            )  # fmt: skip
        owner_ctx = w.ctx(owner.user_id, owner.tenant_id)

        first = await w.svc.request_support_session(staff, owner.tenant_id, "look")
        with pytest.raises(ForbiddenError):  # another workspace's owner cannot end it
            await w.svc.end_support_session(w.ctx(stranger.user_id, stranger.tenant_id), first)
        await w.svc.end_support_session(owner_ctx, first)  # the owner refuses it
        with pytest.raises(NotFoundError):
            await w.svc.approve_support_session(owner_ctx, first)  # an ended request stays ended

        second = await w.svc.request_support_session(staff, owner.tenant_id, "look again")
        await w.svc.approve_support_session(owner_ctx, second)
        await w.svc.end_support_session(staff, second)  # the requester can finish early
        with pytest.raises(ForbiddenError):
            await w.svc.support_token(staff, second)

    _with_world(logins, go)


class MemoryObjects:
    """An in-memory object store with the calls the tenant service uses."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    async def put_object(self, key: str, data: bytes, *, content_type: str | None = None) -> None:
        self.objects[key] = data

    async def list_keys(self, prefix: str) -> list[str]:
        return sorted(k for k in self.objects if k.startswith(prefix))

    async def delete_prefix(self, prefix: str) -> int:
        doomed = [k for k in self.objects if k.startswith(prefix)]
        for k in doomed:
            del self.objects[k]
        return len(doomed)

    async def presign_get(self, key: str, ttl_seconds: int = 900) -> str:
        return f"https://objects.example/{key}?ttl={ttl_seconds}"


def test_the_export_archive_lives_under_the_workspaces_prefix_and_the_purge_empties_it(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        objects = MemoryObjects()
        w.svc._objects = objects  # type: ignore[assignment]  # noqa: SLF001
        mine = await w.svc.register(_email(), PASSWORD, "Archive Me")
        other = await w.svc.register(_email(), PASSWORD, "Keep Me")
        objects.objects[f"tenants/{other.tenant_id}/exports/theirs.json"] = b"{}"
        ctx = w.ctx(mine.user_id, mine.tenant_id)

        data = await w.svc.export_tenant(ctx)
        assert data["download_url"].startswith("https://objects.example/tenants/")
        assert (
            str(mine.tenant_id) in data["download_url"]
            and data["download_expires_in_seconds"] == 900
        )
        mine_keys = await objects.list_keys(f"tenants/{mine.tenant_id}/")
        assert len(mine_keys) == 1 and "exports/export-" in mine_keys[0]

        admin = TenantContext(
            tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role=Role.PLATFORM_ADMIN
        )
        await w.svc.request_deletion(ctx, confirm_name="Archive Me")
        w.clock.advance_to(START + timedelta(days=31))
        await w.svc.purge_tenant(admin, mine.tenant_id)
        assert await objects.list_keys(f"tenants/{mine.tenant_id}/") == []  # all of mine gone
        assert await objects.list_keys(f"tenants/{other.tenant_id}/") != []  # theirs untouched

    _with_world(logins, go)


def test_a_purge_stops_before_touching_the_database_if_the_store_cannot_be_emptied(
    scratch_dsn: str, logins: dict[str, str]
) -> None:
    async def go(w: World) -> None:
        class Stuck(MemoryObjects):
            async def delete_prefix(self, prefix: str) -> int:
                return 0  # claims success but deletes nothing

        objects = Stuck()
        w.svc._objects = objects  # type: ignore[assignment]  # noqa: SLF001
        reg = await w.svc.register(_email(), PASSWORD, "Stuck Store")
        ctx = w.ctx(reg.user_id, reg.tenant_id)
        objects.objects[f"tenants/{reg.tenant_id}/exports/x.json"] = b"{}"
        admin = TenantContext(
            tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role=Role.PLATFORM_ADMIN
        )
        await w.svc.request_deletion(ctx, confirm_name="Stuck Store")
        w.clock.advance_to(START + timedelta(days=31))
        with pytest.raises(RuntimeError, match="object"):
            await w.svc.purge_tenant(admin, reg.tenant_id)
        assert await w.svc.tenant_status(reg.tenant_id) == "pending_deletion"  # nothing was purged

    _with_world(logins, go)
