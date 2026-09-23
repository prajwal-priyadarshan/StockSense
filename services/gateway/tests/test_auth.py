from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from stocksense_gateway.auth import create_token, require_auth, verify_token

# PyJWT validates `exp` against the real wall clock internally (it has no injectable Clock), so
# token fixtures here must be minted relative to real "now", not a fixed historical timestamp -
# otherwise the token is expired by the time this test actually runs.
NOW = datetime.now(UTC)


def test_create_and_verify_token_round_trips() -> None:
    token = create_token("secret", subject="user-1", now=NOW)
    assert verify_token("secret", token) == "user-1"


def test_verify_token_rejects_wrong_secret() -> None:
    token = create_token("secret", subject="user-1", now=NOW)
    with pytest.raises(HTTPException) as exc_info:
        verify_token("wrong-secret", token)
    assert exc_info.value.status_code == 401


def test_verify_token_rejects_expired_token() -> None:
    token = create_token("secret", subject="user-1", now=NOW, ttl=timedelta(seconds=-1))
    with pytest.raises(HTTPException) as exc_info:
        verify_token("secret", token)
    assert exc_info.value.status_code == 401


def test_require_auth_rejects_missing_header() -> None:
    from unittest.mock import MagicMock

    request = MagicMock()
    request.headers = {}
    dependency = require_auth("secret")
    with pytest.raises(HTTPException) as exc_info:
        dependency(request)
    assert exc_info.value.status_code == 401


def test_require_auth_accepts_valid_bearer_token() -> None:
    from unittest.mock import MagicMock

    token = create_token("secret", subject="user-1", now=NOW)
    request = MagicMock()
    request.headers = {"Authorization": f"Bearer {token}"}
    dependency = require_auth("secret")
    assert dependency(request) == "user-1"
