import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from stocksense_gateway.auth import require_auth, tenant_of
from stocksense_security import KeyRing, issue_access_token
from stocksense_tenancy import Role

NOW = datetime(2026, 11, 17, 10, 0, tzinfo=UTC)
KEYS = KeyRing.from_secrets("a-signing-secret-that-is-long-enough-1234")
TENANT = uuid.UUID("11111111-1111-1111-1111-111111111111")
USER = uuid.UUID("22222222-2222-2222-2222-222222222222")


def _request(header: str | None, now: datetime = NOW) -> SimpleNamespace:
    headers = {} if header is None else {"Authorization": header}
    app_state = SimpleNamespace(clock=SimpleNamespace(now=lambda: now))
    return SimpleNamespace(
        headers=headers,
        app=SimpleNamespace(state=SimpleNamespace(app_state=app_state)),
        state=SimpleNamespace(),
    )


def _bearer(**kw: object) -> str:
    args: dict[str, object] = {"user_id": USER, "tenant_id": TENANT, "role": "trader", "now": NOW}
    args.update(kw)
    return "Bearer " + issue_access_token(KEYS, **args)  # type: ignore[arg-type]


def test_a_valid_token_sets_the_tenant_context_from_its_claims() -> None:
    request = _request(_bearer())
    claims = require_auth(KEYS)(request)  # type: ignore[arg-type]
    ctx = tenant_of(request)  # type: ignore[arg-type]
    assert (ctx.tenant_id, ctx.user_id, ctx.role) == (TENANT, USER, Role.TRADER)
    assert claims.jti


@pytest.mark.parametrize("header", [None, "", "Basic abc", "Bearer", "Bearer not-a-token"])
def test_missing_or_malformed_credentials_are_401(header: str | None) -> None:
    with pytest.raises(HTTPException) as exc_info:
        require_auth(KEYS)(_request(header))  # type: ignore[arg-type]
    assert exc_info.value.status_code == 401


def test_an_expired_token_is_401_by_the_apps_clock() -> None:
    request = _request(_bearer(), now=NOW + timedelta(minutes=16))
    with pytest.raises(HTTPException) as exc_info:
        require_auth(KEYS)(request)  # type: ignore[arg-type]
    assert exc_info.value.status_code == 401


def test_a_token_signed_with_another_key_is_401() -> None:
    other = KeyRing.from_secrets("another-signing-secret-that-is-long-123456")
    token = issue_access_token(other, user_id=USER, tenant_id=TENANT, role="owner", now=NOW)
    with pytest.raises(HTTPException) as exc_info:
        require_auth(KEYS)(_request(f"Bearer {token}"))  # type: ignore[arg-type]
    assert exc_info.value.status_code == 401


def test_an_unknown_role_is_401() -> None:
    with pytest.raises(HTTPException) as exc_info:
        require_auth(KEYS)(_request(_bearer(role="superuser")))  # type: ignore[arg-type]
    assert exc_info.value.status_code == 401


def test_a_handler_without_a_context_is_refused() -> None:
    with pytest.raises(HTTPException) as exc_info:
        tenant_of(_request(None))  # type: ignore[arg-type]
    assert exc_info.value.status_code == 401
