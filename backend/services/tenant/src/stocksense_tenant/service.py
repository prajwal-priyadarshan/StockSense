"""The tenant service (REMAINING-WORK A-33 to A-41): accounts, workspaces, members, broker
connections and suspension. It runs as the `stocksense_tenantsvc` database login, the only one that
may create tenants and users.

Rules this file keeps:
- Every state change writes its audit entry in the same transaction.
- Errors never reveal whether an email exists or which half of a credential was wrong.
- A tenant is always chosen from verified membership, never from a client-supplied value alone.
- Events are published only after the transaction commits, so a rolled-back action emits nothing.
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Protocol

import asyncpg
from stocksense_clock import Clock
from stocksense_data_access import PostgresPool
from stocksense_security import (
    KeyCustodian,
    KeyRing,
    SealedCredential,
    WrappedKey,
    hash_password,
    hash_refresh_token,
    issue_access_token,
    needs_rehash,
    new_refresh_token,
    open_credential,
    seal_credential,
    verify_password,
)
from stocksense_security.tokens import ACCESS_TTL
from stocksense_tenancy import (
    NO_TENANT,
    TENANT_TABLES,
    Role,
    TenantContext,
    tenant_object_key,
    tenant_prefix,
)

from stocksense_tenant.audit import AuditLog
from stocksense_tenant.errors import (
    AuthenticationError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    SuspendedError,
    ValidationError,
)
from stocksense_tenant.events import EventSink, NullEvents

MAX_SUPPORT_MINUTES = 240  # the longest a support session can be approved for (A-37)
DELETION_RETENTION = timedelta(days=30)  # how long a deletion can still be undone (A-40)

REFRESH_TTL = timedelta(days=30)
MEMBER_ROLES = ("owner", "trader", "member", "viewer")
_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]+$")
# Verified against for unknown emails, so a missing account costs the same time as a wrong password.
_TIMING_HASH = hash_password("a-password-nobody-will-ever-use")


class ObjectPort(Protocol):
    """The part of the object store the tenant service uses."""

    async def put_object(
        self, key: str, data: bytes, *, content_type: str | None = None
    ) -> None: ...
    async def list_keys(self, prefix: str) -> list[str]: ...
    async def delete_prefix(self, prefix: str) -> int: ...
    async def presign_get(self, key: str, ttl_seconds: int = 900) -> str: ...


@dataclass(frozen=True)
class Tokens:
    access_token: str
    refresh_token: str
    expires_in: int
    tenant_id: uuid.UUID
    role: str


@dataclass(frozen=True)
class Membership:
    tenant_id: uuid.UUID
    name: str
    role: str
    status: str


@dataclass(frozen=True)
class Registered:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    tokens: Tokens


def _normalise_email(email: str) -> str:
    cleaned = email.strip().lower()
    if len(cleaned) > 254 or not _EMAIL.match(cleaned):
        raise ValidationError("enter a valid email address")
    return cleaned


def _pack_refresh(tenant_id: uuid.UUID, token: str) -> str:
    """The tenant id is not secret; it only tells us which tenant's sessions to look in."""
    return f"{tenant_id.hex}.{token}"


def _unpack_refresh(packed: str) -> tuple[uuid.UUID, str]:
    head, _, rest = packed.partition(".")
    try:
        return uuid.UUID(hex=head), packed
    except ValueError as exc:
        raise AuthenticationError("invalid or expired session") from exc


class TenantService:
    def __init__(
        self,
        pool: PostgresPool,
        *,
        keys: KeyRing,
        custodian: KeyCustodian,
        clock: Clock,
        events: EventSink | None = None,
        audit: AuditLog | None = None,
        objects: ObjectPort | None = None,
    ) -> None:
        self._objects = objects  # the object store, for export archives and deletion (A-39, A-40)
        self._pool = pool
        self._keys = keys
        self._custodian = custodian
        self._clock = clock
        self._events: EventSink = events or NullEvents()
        self._audit = audit or AuditLog()

    @classmethod
    def from_secrets(
        cls,
        pool: PostgresPool,
        *,
        master_key_b64: str,
        signing_secret: str,
        retired_signing_secrets: tuple[str, ...] = (),
        clock: Clock,
        objects: ObjectPort | None = None,
    ) -> TenantService:
        """Build the service from configuration values, so composition roots never touch the key
        custodian themselves (only this package may unwrap tenant keys)."""
        return cls(
            pool,
            keys=KeyRing.from_secrets(signing_secret, retired_signing_secrets),
            custodian=KeyCustodian.from_base64(master_key_b64),
            clock=clock,
            objects=objects,
        )

    # ------------------------------------------------------------------ helpers

    @staticmethod
    async def _scope(
        conn: Any, tenant_id: uuid.UUID | None = None, user_id: uuid.UUID | None = None
    ) -> None:
        if tenant_id is not None:
            await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(tenant_id))
        if user_id is not None:
            await conn.execute("SELECT set_config('app.user_id', $1, true)", str(user_id))

    async def _after_commit(
        self, events: list[tuple[str, uuid.UUID | None, dict[str, Any]]]
    ) -> None:
        for event_type, tenant_id, payload in events:
            await self._events.publish(event_type, tenant_id, payload)

    async def _issue_tokens(
        self, conn: Any, *, user_id: uuid.UUID, tenant_id: uuid.UUID, role: str, now: datetime
    ) -> Tokens:
        await self._scope(conn, tenant_id)
        refresh = new_refresh_token()
        packed = _pack_refresh(tenant_id, refresh.token)
        await conn.execute(
            "INSERT INTO tenant.sessions (user_id, refresh_token_hash, expires_at) "
            "VALUES ($1, $2, $3)",
            user_id,
            hash_refresh_token(packed),
            now + REFRESH_TTL,
        )
        access = issue_access_token(
            self._keys, user_id=user_id, tenant_id=tenant_id, role=role, now=now
        )
        return Tokens(
            access_token=access,
            refresh_token=packed,
            expires_in=int(ACCESS_TTL.total_seconds()),
            tenant_id=tenant_id,
            role=role,
        )

    async def _create_workspace(
        self,
        conn: Any,
        *,
        user_id: uuid.UUID,
        name: str,
        plan: str,
        now: datetime,
        request_id: str | None,
        ip: str | None,
    ) -> uuid.UUID:
        """Tenant, owner membership, data key, default settings and watchlist, in the caller's
        transaction: a partially created workspace cannot exist."""
        tenant_id = await conn.fetchval(
            "INSERT INTO platform.tenants (name, plan_id) VALUES ($1, $2) RETURNING tenant_id",
            name,
            plan,
        )
        await self._scope(conn, tenant_id, user_id)
        await conn.execute(
            "INSERT INTO tenant.members (tenant_id, user_id, role) VALUES ($1, $2, 'owner')",
            tenant_id,
            user_id,
        )
        wrapped = self._custodian.new_tenant_key(tenant_id)
        await conn.execute(
            "INSERT INTO tenant.data_keys (tenant_id, key_version, wrapped_key) "
            "VALUES ($1, $2, $3)",
            tenant_id,
            wrapped.version,
            wrapped.blob,
        )
        await conn.execute(
            "INSERT INTO app.settings (user_id, key, value) VALUES ($1, 'onboarding', $2::jsonb)",
            user_id,
            json.dumps({"complete": False}),
        )
        await conn.execute(
            "INSERT INTO app.watchlists (user_id, symbols) VALUES ($1, '[]'::jsonb)", user_id
        )
        await self._audit.record(
            conn,
            tenant_id=tenant_id,
            actor_id=user_id,
            actor_type="user",
            action="tenant.created",
            target=str(tenant_id),
            after={"name": name, "plan": plan},
            request_id=request_id,
            ip=ip,
            at=now,
        )
        return uuid.UUID(str(tenant_id))

    # ------------------------------------------------------------------ accounts

    async def register(
        self,
        email: str,
        password: str,
        workspace_name: str | None = None,
        *,
        request_id: str | None = None,
        ip: str | None = None,
    ) -> Registered:
        address = _normalise_email(email)
        try:
            password_hash = hash_password(password)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        name = (workspace_name or "").strip() or f"{address.split('@')[0]}'s workspace"
        if len(name) > 80:
            raise ValidationError("workspace name is too long")
        now = self._clock.now()
        try:
            async with self._pool.transaction() as conn:
                user_id = await conn.fetchval(
                    "INSERT INTO platform.users (email, password_hash) VALUES ($1, $2) "
                    "RETURNING user_id",
                    address,
                    password_hash,
                )
                tenant_id = await self._create_workspace(
                    conn, user_id=user_id, name=name, plan="free", now=now,
                    request_id=request_id, ip=ip,
                )  # fmt: skip
                await self._audit.record(
                    conn, tenant_id=tenant_id, actor_id=user_id, actor_type="user",
                    action="user.registered", target=str(user_id), at=now,
                    request_id=request_id, ip=ip,
                )  # fmt: skip
                tokens = await self._issue_tokens(
                    conn, user_id=user_id, tenant_id=tenant_id, role="owner", now=now
                )
        except asyncpg.UniqueViolationError as exc:
            raise ConflictError("an account with this email already exists") from exc
        await self._after_commit(
            [("tenant.created", tenant_id, {"tenant_id": str(tenant_id), "owner": str(user_id)})]
        )
        return Registered(user_id=user_id, tenant_id=tenant_id, tokens=tokens)

    async def login(
        self,
        email: str,
        password: str,
        tenant_id: uuid.UUID | None = None,
        *,
        request_id: str | None = None,
        ip: str | None = None,
    ) -> Tokens:
        try:
            address = _normalise_email(email)
        except ValidationError as exc:
            verify_password(_TIMING_HASH, password)
            raise AuthenticationError("invalid email or password") from exc
        now = self._clock.now()
        async with self._pool.transaction() as conn:
            row = await conn.fetchrow(
                "SELECT user_id, password_hash FROM platform.users WHERE lower(email) = $1", address
            )
            stored = row["password_hash"] if row and row["password_hash"] else _TIMING_HASH
            ok = verify_password(stored, password) and row is not None
            if not ok:
                await self._audit.record(
                    conn, tenant_id=None, actor_type="user", action="auth.login_failed",
                    target=address, at=now, request_id=request_id, ip=ip,
                )  # fmt: skip
                raise_after = True
            else:
                raise_after = False
                user_id = row["user_id"]
                if needs_rehash(stored):
                    await conn.execute(
                        "UPDATE platform.users SET password_hash = $2 WHERE user_id = $1",
                        user_id,
                        hash_password(password),
                    )
                memberships = await self._memberships(conn, user_id)
                chosen = self._choose(memberships, tenant_id)
                tokens = await self._issue_tokens(
                    conn, user_id=user_id, tenant_id=chosen.tenant_id, role=chosen.role, now=now
                )
                await self._audit.record(
                    conn, tenant_id=chosen.tenant_id, actor_id=user_id, actor_type="user",
                    action="auth.login", at=now, request_id=request_id, ip=ip,
                )  # fmt: skip
        if raise_after:  # raised after the failed-login audit entry committed
            raise AuthenticationError("invalid email or password")
        return tokens

    @staticmethod
    def _choose(memberships: list[Membership], wanted: uuid.UUID | None) -> Membership:
        if not memberships:
            raise AuthenticationError("this account has no workspace")
        if wanted is not None:
            match = next((m for m in memberships if m.tenant_id == wanted), None)
            if match is None:
                raise AuthenticationError("invalid email or password")  # same message: no probing
        else:
            match = memberships[0]
        if match.status == "suspended":
            raise SuspendedError("this workspace is suspended")
        if match.status != "active":
            raise AuthenticationError("invalid email or password")
        return match

    async def _memberships(self, conn: Any, user_id: uuid.UUID) -> list[Membership]:
        # Scoped by user, not tenant: the nil tenant makes the strict policy match nothing, and the
        # read-only user_membership policy returns this user's own rows.
        await self._scope(conn, NO_TENANT, user_id)
        rows = await conn.fetch(
            "SELECT m.tenant_id, t.name, m.role, t.status FROM tenant.members m "
            "JOIN platform.tenants t USING (tenant_id) WHERE m.user_id = $1 "
            "ORDER BY m.created_known_time, m.tenant_id",
            user_id,
        )
        return [Membership(r["tenant_id"], r["name"], r["role"], r["status"]) for r in rows]

    async def memberships(self, user_id: uuid.UUID) -> list[Membership]:
        async with self._pool.transaction() as conn:
            return await self._memberships(conn, user_id)

    async def refresh(self, refresh_token: str) -> Tokens:
        """Rotate: the presented token is retired and a new pair issued. Presenting an already
        retired token means it was copied, so every session of that user in that tenant ends."""
        tenant_id, packed = _unpack_refresh(refresh_token)
        now = self._clock.now()
        reuse = False
        async with self._pool.transaction() as conn:
            await self._scope(conn, tenant_id)
            session = await conn.fetchrow(
                "SELECT session_id, user_id, expires_at, revoked_at FROM tenant.sessions "
                "WHERE refresh_token_hash = $1 FOR UPDATE",
                hash_refresh_token(packed),
            )
            if session is None:
                raise AuthenticationError("invalid or expired session")
            if session["revoked_at"] is not None:
                await conn.execute(
                    "UPDATE tenant.sessions SET revoked_at = $2 WHERE user_id = $1 "
                    "AND revoked_at IS NULL",
                    session["user_id"],
                    now,
                )
                await self._audit.record(
                    conn, tenant_id=tenant_id, actor_id=session["user_id"], actor_type="system",
                    action="auth.refresh_reuse", target=str(session["session_id"]), at=now,
                )  # fmt: skip
                reuse = True
            elif session["expires_at"] <= now:
                raise AuthenticationError("invalid or expired session")
            else:
                member = await conn.fetchrow(
                    "SELECT m.role, t.status FROM tenant.members m JOIN platform.tenants t "
                    "USING (tenant_id) WHERE m.user_id = $1",
                    session["user_id"],
                )
                if member is None or member["status"] != "active":
                    raise AuthenticationError("invalid or expired session")  # removed or suspended
                await conn.execute(
                    "UPDATE tenant.sessions SET revoked_at = $2 WHERE session_id = $1",
                    session["session_id"],
                    now,
                )
                tokens = await self._issue_tokens(
                    conn, user_id=session["user_id"], tenant_id=tenant_id,
                    role=member["role"], now=now,
                )  # fmt: skip
        if reuse:  # the revocation above committed; the caller still gets a refusal
            raise AuthenticationError("invalid or expired session")
        return tokens

    async def logout(self, refresh_token: str) -> None:
        try:
            tenant_id, packed = _unpack_refresh(refresh_token)
        except AuthenticationError:
            return
        now = self._clock.now()
        async with self._pool.transaction() as conn:
            await self._scope(conn, tenant_id)
            await conn.execute(
                "UPDATE tenant.sessions SET revoked_at = $2 WHERE refresh_token_hash = $1 "
                "AND revoked_at IS NULL",
                hash_refresh_token(packed),
                now,
            )

    async def create_workspace(
        self, user_id: uuid.UUID, name: str, *, request_id: str | None = None, ip: str | None = None
    ) -> Tokens:
        cleaned = name.strip()
        if not cleaned or len(cleaned) > 80:
            raise ValidationError("workspace name must be 1 to 80 characters")
        now = self._clock.now()
        async with self._pool.transaction() as conn:
            exists = await conn.fetchval("SELECT 1 FROM platform.users WHERE user_id = $1", user_id)
            if not exists:
                raise NotFoundError("unknown user")
            tenant_id = await self._create_workspace(
                conn, user_id=user_id, name=cleaned, plan="free", now=now,
                request_id=request_id, ip=ip,
            )  # fmt: skip
            tokens = await self._issue_tokens(
                conn, user_id=user_id, tenant_id=tenant_id, role="owner", now=now
            )
        await self._after_commit([("tenant.created", tenant_id, {"tenant_id": str(tenant_id)})])
        return tokens

    async def switch_tenant(
        self, user_id: uuid.UUID, tenant_id: uuid.UUID, *, request_id: str | None = None
    ) -> Tokens:
        """Exchange for a token for another workspace, only if the user is a member. The tenant a
        client asks for is never trusted by itself."""
        now = self._clock.now()
        async with self._pool.transaction() as conn:
            chosen = self._choose(await self._memberships(conn, user_id), tenant_id)
            tokens = await self._issue_tokens(
                conn, user_id=user_id, tenant_id=chosen.tenant_id, role=chosen.role, now=now
            )
            await self._audit.record(
                conn, tenant_id=chosen.tenant_id, actor_id=user_id, actor_type="user",
                action="auth.switch_tenant", at=now, request_id=request_id,
            )  # fmt: skip
        return tokens

    # ------------------------------------------------------------------ members

    @staticmethod
    def _require_owner(ctx: TenantContext) -> None:
        if ctx.role is not Role.OWNER:
            raise ForbiddenError("only a workspace owner can do this")

    async def list_members(self, ctx: TenantContext) -> list[dict[str, Any]]:
        async with self._pool.transaction() as conn:
            await self._scope(conn, ctx.tenant_id)
            rows = await conn.fetch(
                "SELECT m.user_id, u.email, u.display_name, m.role FROM tenant.members m "
                "JOIN platform.users u USING (user_id) ORDER BY m.created_known_time"
            )
        return [dict(r) for r in rows]

    async def record_action(
        self,
        ctx: TenantContext,
        action: str,
        *,
        target: str | None = None,
        before: Any = None,
        after: Any = None,
        request_id: str | None = None,
        ip: str | None = None,
    ) -> None:
        """Audit an action taken outside this service (a trade approval, a kill-switch toggle) in
        the caller's own tenant chain (A-51). It commits on its own, so callers decide the order:
        audit before an effect that must never go unrecorded, after one that must never be
        blocked."""
        async with self._pool.transaction() as conn:
            await self._scope(conn, ctx.tenant_id)
            await self._audit.record(
                conn,
                tenant_id=ctx.tenant_id,
                actor_type="user",
                actor_id=ctx.user_id,
                action=action,
                at=self._clock.now(),
                target=target,
                before=before,
                after=after,
                request_id=request_id,
                ip=ip,
            )

    async def audit_entries(
        self, ctx: TenantContext, *, before: int | None = None, limit: int = 50
    ) -> dict[str, Any]:
        """The tenant's own audit trail, newest first, by cursor (A-52). Owners only: the log
        names who did what, including other members. `next_cursor` is the id to pass as `before`
        for the next page, or None at the end."""
        self._require_owner(ctx)
        limit = max(1, min(limit, 200))
        async with self._pool.transaction() as conn:
            await self._scope(conn, ctx.tenant_id)
            rows = await conn.fetch(
                "SELECT audit_id, actor_id, actor_type, action, target, before, after, "
                "request_id, known_time FROM platform.audit_log "
                "WHERE tenant_id = $1 AND ($2::bigint IS NULL OR audit_id < $2) "
                "ORDER BY audit_id DESC LIMIT $3",
                ctx.tenant_id,
                before,
                limit + 1,
            )
        page = rows[:limit]
        entries = [
            {
                "audit_id": r["audit_id"],
                "actor_id": str(r["actor_id"]) if r["actor_id"] else None,
                "actor_type": r["actor_type"],
                "action": r["action"],
                "target": r["target"],
                "before": json.loads(r["before"]) if r["before"] is not None else None,
                "after": json.loads(r["after"]) if r["after"] is not None else None,
                "request_id": r["request_id"],
                "at": r["known_time"].isoformat(),
            }
            for r in page
        ]
        more = len(rows) > limit
        return {"entries": entries, "next_cursor": page[-1]["audit_id"] if more else None}

    async def add_member(
        self, ctx: TenantContext, email: str, role: str, *, request_id: str | None = None
    ) -> uuid.UUID:
        self._require_owner(ctx)
        if role not in MEMBER_ROLES:
            raise ValidationError("unknown role")
        address = _normalise_email(email)
        now = self._clock.now()
        async with self._pool.transaction() as conn:
            user_id = await conn.fetchval(
                "SELECT user_id FROM platform.users WHERE lower(email) = $1", address
            )
            if user_id is None:
                raise NotFoundError("that person has no account yet; ask them to register first")
            await self._scope(conn, ctx.tenant_id)
            try:
                await conn.execute(
                    "INSERT INTO tenant.members (tenant_id, user_id, role) VALUES ($1, $2, $3)",
                    ctx.tenant_id, user_id, role,
                )  # fmt: skip
            except asyncpg.UniqueViolationError as exc:
                raise ConflictError("already a member") from exc
            await self._audit.record(
                conn, tenant_id=ctx.tenant_id, actor_id=ctx.user_id, actor_type="user",
                action="member.added", target=str(user_id), after={"role": role}, at=now,
                request_id=request_id,
            )  # fmt: skip
        await self._after_commit(
            [("member.changed", ctx.tenant_id, {"user_id": str(user_id), "role": role})]
        )
        return user_id  # type: ignore[no-any-return]

    async def _owner_count(self, conn: Any) -> int:
        return int(await conn.fetchval("SELECT count(*) FROM tenant.members WHERE role = 'owner'"))

    async def change_role(
        self, ctx: TenantContext, user_id: uuid.UUID, role: str, *, request_id: str | None = None
    ) -> None:
        self._require_owner(ctx)
        if role not in MEMBER_ROLES:
            raise ValidationError("unknown role")
        now = self._clock.now()
        async with self._pool.transaction() as conn:
            await self._scope(conn, ctx.tenant_id)
            before = await conn.fetchval(
                "SELECT role FROM tenant.members WHERE user_id = $1", user_id
            )
            if before is None:
                raise NotFoundError("not a member")
            if before == "owner" and role != "owner" and await self._owner_count(conn) <= 1:
                raise ConflictError("a workspace needs at least one owner")
            await conn.execute(
                "UPDATE tenant.members SET role = $2 WHERE user_id = $1", user_id, role
            )
            await conn.execute(
                "UPDATE tenant.sessions SET revoked_at = $2 WHERE user_id = $1 "
                "AND revoked_at IS NULL",
                user_id, now,
            )  # fmt: skip
            await self._audit.record(
                conn, tenant_id=ctx.tenant_id, actor_id=ctx.user_id, actor_type="user",
                action="member.role_changed", target=str(user_id),
                before={"role": before}, after={"role": role}, at=now, request_id=request_id,
            )  # fmt: skip
        await self._after_commit(
            [("member.changed", ctx.tenant_id, {"user_id": str(user_id), "role": role})]
        )

    async def remove_member(
        self, ctx: TenantContext, user_id: uuid.UUID, *, request_id: str | None = None
    ) -> None:
        self._require_owner(ctx)
        now = self._clock.now()
        async with self._pool.transaction() as conn:
            await self._scope(conn, ctx.tenant_id)
            before = await conn.fetchval(
                "SELECT role FROM tenant.members WHERE user_id = $1", user_id
            )
            if before is None:
                raise NotFoundError("not a member")
            if before == "owner" and await self._owner_count(conn) <= 1:
                raise ConflictError("a workspace needs at least one owner")
            await conn.execute("DELETE FROM tenant.members WHERE user_id = $1", user_id)
            await conn.execute(
                "UPDATE tenant.sessions SET revoked_at = $2 WHERE user_id = $1 "
                "AND revoked_at IS NULL",
                user_id, now,
            )  # fmt: skip
            await self._audit.record(
                conn, tenant_id=ctx.tenant_id, actor_id=ctx.user_id, actor_type="user",
                action="member.removed", target=str(user_id), before={"role": before}, at=now,
                request_id=request_id,
            )  # fmt: skip
        await self._after_commit(
            [("member.changed", ctx.tenant_id, {"user_id": str(user_id), "role": None})]
        )

    # ------------------------------------------------------------------ broker connections

    async def _data_key(self, conn: Any, tenant_id: uuid.UUID, reason: str) -> tuple[Any, int]:
        row = await conn.fetchrow(
            "SELECT key_version, wrapped_key FROM tenant.data_keys WHERE destroyed_at IS NULL "
            "AND wrapped_key IS NOT NULL ORDER BY key_version DESC LIMIT 1"
        )
        if row is None:
            raise NotFoundError("this workspace has no usable data key")
        key = self._custodian.unwrap(
            tenant_id, WrappedKey(row["key_version"], bytes(row["wrapped_key"])), reason=reason
        )
        return key, int(row["key_version"])

    async def connect_broker(
        self,
        ctx: TenantContext,
        provider: str,
        credentials: str,
        *,
        request_id: str | None = None,
    ) -> uuid.UUID:
        """Store a broker credential, encrypted under the tenant's own key. The plaintext is never
        written anywhere. Emits `broker.connected`."""
        self._require_owner(ctx)
        if not re.fullmatch(r"[a-z0-9_]{2,32}", provider):
            raise ValidationError("unknown provider")
        if not credentials:
            raise ValidationError("credentials are required")
        now = self._clock.now()
        async with self._pool.transaction() as conn:
            await self._scope(conn, ctx.tenant_id)
            key, version = await self._data_key(
                conn, ctx.tenant_id, reason=f"broker.connect:{provider}"
            )
            sealed = seal_credential(
                key, ctx.tenant_id, version, credentials, purpose=f"broker:{provider}"
            )
            connection_id = await conn.fetchval(
                "INSERT INTO tenant.broker_connections (provider, ciphertext, key_version) "
                "VALUES ($1, $2, $3) RETURNING connection_id",
                provider, sealed.ciphertext, sealed.key_version,
            )  # fmt: skip
            await self._audit.record(
                conn, tenant_id=ctx.tenant_id, actor_id=ctx.user_id, actor_type="user",
                action="broker.connected", target=str(connection_id), after={"provider": provider},
                at=now, request_id=request_id,
            )  # fmt: skip
        await self._after_commit(
            [
                (
                    "broker.connected",
                    ctx.tenant_id,
                    {"connection_id": str(connection_id), "provider": provider},
                )
            ]
        )
        return connection_id  # type: ignore[no-any-return]

    async def disconnect_broker(
        self, ctx: TenantContext, connection_id: uuid.UUID, *, request_id: str | None = None
    ) -> None:
        """Delete the ciphertext (not just mark it) and emit `broker.disconnected`, so the feed
        drops this tenant's contribution."""
        self._require_owner(ctx)
        now = self._clock.now()
        async with self._pool.transaction() as conn:
            await self._scope(conn, ctx.tenant_id)
            row = await conn.fetchrow(
                "UPDATE tenant.broker_connections SET ciphertext = '\\x'::bytea, "
                "disconnected_at = $2 "
                "WHERE connection_id = $1 AND disconnected_at IS NULL RETURNING provider",
                connection_id, now,
            )  # fmt: skip
            if row is None:
                raise NotFoundError("no such active connection")
            await self._audit.record(
                conn, tenant_id=ctx.tenant_id, actor_id=ctx.user_id, actor_type="user",
                action="broker.disconnected", target=str(connection_id),
                before={"provider": row["provider"]}, at=now, request_id=request_id,
            )  # fmt: skip
        await self._after_commit(
            [("broker.disconnected", ctx.tenant_id, {"connection_id": str(connection_id)})]
        )

    async def read_broker_credentials(
        self, ctx: TenantContext, connection_id: uuid.UUID, *, reason: str
    ) -> str:
        """For the one caller that must use a credential (placing or syncing). Logged with the
        reason on the key unwrap and as an audit entry."""
        if ctx.role not in (Role.SYSTEM, Role.TRADER):
            self._require_owner(ctx)
        now = self._clock.now()
        async with self._pool.transaction() as conn:
            await self._scope(conn, ctx.tenant_id)
            row = await conn.fetchrow(
                "SELECT provider, ciphertext, key_version FROM tenant.broker_connections "
                "WHERE connection_id = $1 AND disconnected_at IS NULL",
                connection_id,
            )
            if row is None:
                raise NotFoundError("no such active connection")
            key, _ = await self._data_key(conn, ctx.tenant_id, reason=reason)
            await self._audit.record(
                conn, tenant_id=ctx.tenant_id, actor_id=ctx.user_id, actor_type="system"
                if ctx.role is Role.SYSTEM else "user",
                action="broker.credential_read", target=str(connection_id),
                after={"reason": reason}, at=now,
            )  # fmt: skip
        return open_credential(
            key,
            ctx.tenant_id,
            SealedCredential(row["key_version"], bytes(row["ciphertext"])),
            purpose=f"broker:{row['provider']}",
        )

    # ------------------------------------------------------------------ suspension

    async def set_suspended(
        self,
        actor: TenantContext,
        tenant_id: uuid.UUID,
        suspended: bool,
        reason: str,
        *,
        request_id: str | None = None,
    ) -> None:
        if actor.role is not Role.PLATFORM_ADMIN:
            raise ForbiddenError("platform administrators only")
        if suspended and not reason.strip():
            raise ValidationError("a reason is required")
        now = self._clock.now()
        new_status = "suspended" if suspended else "active"
        async with self._pool.transaction() as conn:
            row = await conn.fetchrow(
                "UPDATE platform.tenants SET status = $2, status_reason = $3 WHERE tenant_id = $1 "
                "AND status IN ('active', 'suspended') RETURNING tenant_id",
                tenant_id, new_status, reason if suspended else None,
            )  # fmt: skip
            if row is None:
                raise NotFoundError("no such workspace, or it is being deleted")
            if suspended:  # sessions end now; the access token's remaining 15 minutes are checked
                await self._scope(conn, tenant_id)  # against tenant status by the gateway
                await conn.execute(
                    "UPDATE tenant.sessions SET revoked_at = $1 WHERE revoked_at IS NULL", now
                )
            await self._scope(conn, tenant_id)
            for chain in (tenant_id, None):
                await self._audit.record(
                    conn, tenant_id=chain, actor_id=actor.user_id, actor_type="platform",
                    action="tenant.suspended" if suspended else "tenant.unsuspended",
                    target=str(tenant_id), after={"reason": reason}, at=now, request_id=request_id,
                )  # fmt: skip
        await self._after_commit(
            [("tenant.suspended", tenant_id, {"tenant_id": str(tenant_id), "suspended": suspended})]
        )

    # ------------------------------------------------------------------ connections, export, delete

    async def list_broker_connections(self, ctx: TenantContext) -> list[dict[str, Any]]:
        """The workspace's broker connections. Never the ciphertext, never a credential."""
        async with self._pool.transaction() as conn:
            await self._scope(conn, ctx.tenant_id)
            rows = await conn.fetch(
                "SELECT connection_id, provider, created_known_time, disconnected_at "
                "FROM tenant.broker_connections ORDER BY created_known_time"
            )
        return [
            {
                "connection_id": str(r["connection_id"]),
                "provider": r["provider"],
                "connected_at": r["created_known_time"].isoformat(),
                "disconnected_at": r["disconnected_at"].isoformat()
                if r["disconnected_at"]
                else None,
                "active": r["disconnected_at"] is None,
            }
            for r in rows
        ]

    async def tenant_status(self, tenant_id: uuid.UUID) -> str | None:
        """`active`, `suspended`, `pending_deletion`, `deleted`, or None for no such workspace.
        The gateway asks this (with a short cache) so a suspension reaches live access tokens."""
        async with self._pool.transaction() as conn:
            value = await conn.fetchval(
                "SELECT status FROM platform.tenants WHERE tenant_id = $1", tenant_id
            )
        return None if value is None else str(value)

    async def export_tenant(
        self, ctx: TenantContext, *, request_id: str | None = None
    ) -> dict[str, Any]:
        """Everything the workspace owns, as one machine-readable document (A-39): every row of
        every tenant table, its members and its audit trail. Broker connections appear as
        metadata only, never as credentials. Owners only, and the export itself is audited."""
        self._require_owner(ctx)
        now = self._clock.now()
        tables: dict[str, list[Any]] = {}
        async with self._pool.transaction() as conn:
            await self._scope(conn, ctx.tenant_id)
            for table in TENANT_TABLES:  # a fixed registry, never user input
                rows = await conn.fetch(f"SELECT to_jsonb(t) AS row FROM {table} t")  # noqa: S608
                tables[table] = [
                    json.loads(r["row"]) if isinstance(r["row"], str) else r["row"] for r in rows
                ]
            members = await conn.fetch(
                "SELECT m.user_id, u.email, m.role, m.created_known_time FROM tenant.members m "
                "JOIN platform.users u USING (user_id) ORDER BY m.created_known_time"
            )
            audit = await conn.fetch(
                "SELECT audit_id, actor_type, action, target, before, after, known_time "
                "FROM platform.audit_log WHERE tenant_id = $1 ORDER BY audit_id",
                ctx.tenant_id,
            )
            await self._audit.record(
                conn, tenant_id=ctx.tenant_id, actor_id=ctx.user_id, actor_type="user",
                action="tenant.exported", target=str(ctx.tenant_id), at=now, request_id=request_id,
            )  # fmt: skip
        connections = await self.list_broker_connections(ctx)
        document: dict[str, Any] = {
            "tenant_id": str(ctx.tenant_id),
            "exported_at": now.isoformat(),
            "tables": tables,
            "members": [
                {
                    "user_id": str(m["user_id"]),
                    "email": m["email"],
                    "role": m["role"],
                    "added_at": m["created_known_time"].isoformat(),
                }
                for m in members
            ],
            "broker_connections": connections,
            "audit": [
                {
                    "audit_id": a["audit_id"],
                    "actor_type": a["actor_type"],
                    "action": a["action"],
                    "target": a["target"],
                    "before": json.loads(a["before"]) if a["before"] is not None else None,
                    "after": json.loads(a["after"]) if a["after"] is not None else None,
                    "at": a["known_time"].isoformat(),
                }
                for a in audit
            ],
        }
        if self._objects is not None:
            # Also keep the archive under the workspace's own prefix and hand back a short-lived
            # link, so a large export need not travel through an API response (A-39).
            name = f"export-{now.strftime('%Y%m%dT%H%M%SZ')}.json"
            key = tenant_object_key(ctx.tenant_id, "exports", name)
            await self._objects.put_object(
                key, json.dumps(document).encode(), content_type="application/json"
            )
            document["download_url"] = await self._objects.presign_get(key, 900)
            document["download_expires_in_seconds"] = 900
        return document

    async def request_deletion(
        self, ctx: TenantContext, *, confirm_name: str, request_id: str | None = None
    ) -> datetime:
        """Start deleting a workspace (A-40). The owner must type the workspace name. The
        workspace is suspended at once (sessions end, login is refused) and nothing is destroyed
        until the retention window has passed, so a mistake can still be undone by the platform."""
        self._require_owner(ctx)
        now = self._clock.now()
        async with self._pool.transaction() as conn:
            name = await conn.fetchval(
                "SELECT name FROM platform.tenants WHERE tenant_id = $1 AND status = 'active'",
                ctx.tenant_id,
            )
            if name is None:
                raise NotFoundError("this workspace is not active")
            if confirm_name.strip() != name:
                raise ValidationError("type the workspace name exactly to confirm deletion")
            await conn.execute(
                "UPDATE platform.tenants SET status = 'pending_deletion', "
                "deletion_requested_at = $2, "
                "status_reason = 'deletion requested by the owner' WHERE tenant_id = $1",
                ctx.tenant_id,
                now,
            )
            await self._scope(conn, ctx.tenant_id)
            await conn.execute(
                "UPDATE tenant.sessions SET revoked_at = $1 WHERE revoked_at IS NULL", now
            )
            await self._audit.record(
                conn, tenant_id=ctx.tenant_id, actor_id=ctx.user_id, actor_type="user",
                action="tenant.deletion_requested", target=str(ctx.tenant_id), at=now,
                request_id=request_id,
            )  # fmt: skip
        await self._after_commit(
            [
                (
                    "tenant.suspended",
                    ctx.tenant_id,
                    {"tenant_id": str(ctx.tenant_id), "suspended": True},
                )
            ]
        )
        return now

    async def purge_tenant(
        self,
        actor: TenantContext,
        tenant_id: uuid.UUID,
        *,
        retention: timedelta = DELETION_RETENTION,
        request_id: str | None = None,
    ) -> dict[str, int]:
        """Hard-delete a workspace whose retention window has passed (A-40): every row of every
        tenant table, its members and sessions and connections; destroy its data key (so anything
        that survives in a backup is unreadable); tombstone the tenant row. Then count what is
        left; any residual row raises, rolling the whole purge back. Platform administrators
        only. The audit trail is kept: it records actions, not content."""
        if actor.role is not Role.PLATFORM_ADMIN:
            raise ForbiddenError("platform administrators only")
        now = self._clock.now()
        async with self._pool.transaction() as conn:
            row = await conn.fetchrow(
                "SELECT status, deletion_requested_at FROM platform.tenants WHERE tenant_id = $1",
                tenant_id,
            )
            if row is None or row["status"] != "pending_deletion":
                raise NotFoundError("no workspace is pending deletion with that id")
            if now - row["deletion_requested_at"] < retention:
                raise ValidationError("the retention window has not passed yet")
            if self._objects is not None:
                # Objects first: if the store cannot be emptied the purge stops here, before any
                # database row is touched, and can simply be run again.
                await self._objects.delete_prefix(tenant_prefix(tenant_id))
                leftover = await self._objects.list_keys(tenant_prefix(tenant_id))
                if leftover:
                    raise RuntimeError(f"purge left {len(leftover)} object(s) behind")
            await self._scope(conn, tenant_id)
            for table in reversed(TENANT_TABLES):  # children before the rows they reference
                await conn.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed registry
            for table in ("tenant.sessions", "tenant.broker_connections", "tenant.quota_overrides"):
                await conn.execute(f"DELETE FROM {table}")  # noqa: S608
            await conn.execute(
                "UPDATE tenant.data_keys SET wrapped_key = NULL, destroyed_at = $1 "
                "WHERE destroyed_at IS NULL",
                now,
            )
            await conn.execute("DELETE FROM tenant.members")
            residual: dict[str, int] = {}
            for table in (*TENANT_TABLES, "tenant.members", "tenant.sessions",
                          "tenant.broker_connections", "tenant.quota_overrides"):  # fmt: skip
                count = int(await conn.fetchval(f"SELECT count(*) FROM {table}"))  # noqa: S608
                if count:
                    residual[table] = count
            live_keys = int(
                await conn.fetchval(
                    "SELECT count(*) FROM tenant.data_keys WHERE wrapped_key IS NOT NULL"
                )
            )
            if residual or live_keys:
                raise RuntimeError(f"purge left data behind: {residual}, live keys {live_keys}")
            await conn.execute(
                "UPDATE platform.tenants SET status = 'deleted', name = '[deleted]', "
                "status_reason = 'purged' WHERE tenant_id = $1",
                tenant_id,
            )
            await self._audit.record(
                conn, tenant_id=tenant_id, actor_id=actor.user_id, actor_type="platform",
                action="tenant.deleted", target=str(tenant_id), at=now, request_id=request_id,
            )  # fmt: skip
        await self._after_commit([("tenant.deleted", tenant_id, {"tenant_id": str(tenant_id)})])
        return {"rows_remaining": 0}

    # ------------------------------------------------------------------ support sessions

    async def request_support_session(
        self,
        actor: TenantContext,
        tenant_id: uuid.UUID,
        reason: str,
        *,
        request_id: str | None = None,
    ) -> uuid.UUID:
        """Platform staff ask to look at a workspace (A-37). Nothing is visible until its owner
        approves, and the request itself appears in the workspace's own audit trail."""
        if actor.role not in {Role.PLATFORM_SUPPORT, Role.PLATFORM_ADMIN}:
            raise ForbiddenError("platform staff only")
        if not reason.strip():
            raise ValidationError("a reason is required")
        now = self._clock.now()
        async with self._pool.transaction() as conn:
            exists = await conn.fetchval(
                "SELECT 1 FROM platform.tenants WHERE tenant_id = $1 AND status = 'active'",
                tenant_id,
            )
            if exists is None:
                raise NotFoundError("no such active workspace")
            session_id = await conn.fetchval(
                "INSERT INTO platform.support_sessions (tenant_id, requested_by, requested_at) "
                "VALUES ($1, $2, $3) RETURNING session_id",
                tenant_id, actor.user_id, now,
            )  # fmt: skip
            await self._scope(conn, tenant_id)
            await self._audit.record(
                conn, tenant_id=tenant_id, actor_id=actor.user_id, actor_type="support",
                action="support_session.requested", target=str(session_id),
                after={"reason": reason}, at=now, request_id=request_id,
            )  # fmt: skip
        await self._after_commit(
            [("support_session.requested", tenant_id, {"session_id": str(session_id)})]
        )
        return session_id  # type: ignore[no-any-return]

    async def list_support_sessions(self, ctx: TenantContext) -> list[dict[str, Any]]:
        """The workspace's own view of who has asked to look at it, and what was approved."""
        self._require_owner(ctx)
        async with self._pool.transaction() as conn:
            rows = await conn.fetch(
                "SELECT session_id, requested_at, approved_at, expires_at, ended_at "
                "FROM platform.support_sessions WHERE tenant_id = $1 ORDER BY requested_at DESC",
                ctx.tenant_id,
            )
        now = self._clock.now()
        return [
            {
                "session_id": str(r["session_id"]),
                "requested_at": r["requested_at"].isoformat(),
                "approved_at": r["approved_at"].isoformat() if r["approved_at"] else None,
                "expires_at": r["expires_at"].isoformat() if r["expires_at"] else None,
                "status": _support_status(r, now),
            }
            for r in rows
        ]

    async def approve_support_session(
        self,
        ctx: TenantContext,
        session_id: uuid.UUID,
        *,
        minutes: int = 60,
        request_id: str | None = None,
    ) -> datetime:
        """The owner lets the requester in, read-only, for a limited time (default 60 minutes, at
        most four hours). Returns when it expires."""
        self._require_owner(ctx)
        if not 1 <= minutes <= MAX_SUPPORT_MINUTES:
            raise ValidationError(f"minutes must be from 1 to {MAX_SUPPORT_MINUTES}")
        now = self._clock.now()
        expires = now + timedelta(minutes=minutes)
        async with self._pool.transaction() as conn:
            row = await conn.fetchrow(
                "UPDATE platform.support_sessions SET approved_by = $3, approved_at = $2, "
                "expires_at = $4 WHERE session_id = $1 AND tenant_id = $5 "
                "AND approved_at IS NULL AND ended_at IS NULL RETURNING session_id",
                session_id, now, ctx.user_id, expires, ctx.tenant_id,
            )  # fmt: skip
            if row is None:
                raise NotFoundError("no such pending support request")
            await self._scope(conn, ctx.tenant_id)
            await self._audit.record(
                conn, tenant_id=ctx.tenant_id, actor_id=ctx.user_id, actor_type="user",
                action="support_session.approved", target=str(session_id),
                after={"expires_at": expires.isoformat()}, at=now, request_id=request_id,
            )  # fmt: skip
        return expires

    async def end_support_session(
        self, who: TenantContext, session_id: uuid.UUID, *, request_id: str | None = None
    ) -> None:
        """Either side can end a session at any time: the owner (a refusal or a revocation) or
        the staff member who asked."""
        now = self._clock.now()
        async with self._pool.transaction() as conn:
            row = await conn.fetchrow(
                "SELECT tenant_id, requested_by FROM platform.support_sessions "
                "WHERE session_id = $1 AND ended_at IS NULL",
                session_id,
            )
            if row is None:
                raise NotFoundError("no such open support session")
            is_owner = who.role is Role.OWNER and who.tenant_id == row["tenant_id"]
            is_requester = who.user_id == row["requested_by"]
            if not (is_owner or is_requester):
                raise ForbiddenError("only the workspace owner or the requester can end it")
            await conn.execute(
                "UPDATE platform.support_sessions SET ended_at = $2 WHERE session_id = $1",
                session_id, now,
            )  # fmt: skip
            await self._scope(conn, row["tenant_id"])
            await self._audit.record(
                conn, tenant_id=row["tenant_id"], actor_id=who.user_id,
                actor_type="user" if is_owner else "support",
                action="support_session.ended", target=str(session_id), at=now,
                request_id=request_id,
            )  # fmt: skip

    async def support_token(
        self, actor: TenantContext, session_id: uuid.UUID, *, request_id: str | None = None
    ) -> str:
        """A read-only access token for the approved session, valid only until it expires (at
        most 15 minutes at a time, renewed while the session lasts). The server enforces the
        expiry: once the session is over or lapsed no token is issued. The role is
        platform_support, which can read but never write, approve a proposal or place an order."""
        if actor.role not in {Role.PLATFORM_SUPPORT, Role.PLATFORM_ADMIN}:
            raise ForbiddenError("platform staff only")
        now = self._clock.now()
        async with self._pool.transaction() as conn:
            row = await conn.fetchrow(
                "SELECT tenant_id, requested_by, approved_at, expires_at, ended_at "
                "FROM platform.support_sessions WHERE session_id = $1",
                session_id,
            )
            if row is None or row["requested_by"] != actor.user_id:
                raise NotFoundError("no such support session")
            if _support_status(row, now) != "active":
                raise ForbiddenError("this support session is not active")
            await self._scope(conn, row["tenant_id"])
            await self._audit.record(
                conn, tenant_id=row["tenant_id"], actor_id=actor.user_id, actor_type="support",
                action="support_session.accessed", target=str(session_id), at=now,
                request_id=request_id,
            )  # fmt: skip
        ttl = min(ACCESS_TTL, row["expires_at"] - now)
        return issue_access_token(
            self._keys, user_id=actor.user_id, tenant_id=row["tenant_id"],
            role=Role.PLATFORM_SUPPORT.value, now=now, scope="read_only", ttl=ttl,
        )  # fmt: skip


def _support_status(row: Any, now: datetime) -> str:
    if row["ended_at"] is not None:
        return "ended"
    if row["approved_at"] is None:
        return "pending"
    return "active" if row["expires_at"] > now else "expired"


__all__ = [
    "Membership",
    "Registered",
    "TenantService",
    "Tokens",
]
