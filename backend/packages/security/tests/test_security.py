import base64
import json
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from stocksense_security import (
    DecryptionError,
    KeyCustodian,
    KeyRing,
    SealedCredential,
    TokenError,
    UnwrapEvent,
    WrappedKey,
    generate_master_key,
    hash_password,
    hash_refresh_token,
    issue_access_token,
    needs_rehash,
    new_refresh_token,
    open_credential,
    refresh_token_matches,
    seal_credential,
    verify_access_token,
    verify_password,
)

NOW = datetime(2026, 11, 17, 10, 0, tzinfo=UTC)
USER = uuid.UUID("22222222-2222-2222-2222-222222222222")
TENANT = uuid.UUID("11111111-1111-1111-1111-111111111111")
OTHER = uuid.UUID("99999999-9999-9999-9999-999999999999")
SECRET_A = "a" * 40
SECRET_B = "b" * 40


# ------------------------------------------------------------------------------ passwords


def test_password_round_trip_and_wrong_password() -> None:
    stored = hash_password("correct horse battery")
    assert stored.startswith("$argon2id$")
    assert verify_password(stored, "correct horse battery") is True
    assert verify_password(stored, "correct horse batterz") is False


def test_hashes_are_salted() -> None:
    assert hash_password("same password 123") != hash_password("same password 123")


def test_short_passwords_are_refused() -> None:
    with pytest.raises(ValueError):
        hash_password("short")


def test_malformed_or_foreign_hashes_are_a_non_match_not_an_error() -> None:
    assert verify_password("not a hash", "whatever password") is False
    assert verify_password("", "whatever password") is False
    assert needs_rehash("not a hash") is True


def test_a_hash_with_weaker_parameters_asks_to_be_rehashed() -> None:
    from argon2 import PasswordHasher

    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash("some password 123")
    assert needs_rehash(weak) is True
    assert needs_rehash(hash_password("some password 123")) is False


# ------------------------------------------------------------------------------ access tokens


def _token(keys: KeyRing, **kw: object) -> str:
    args: dict[str, object] = {
        "user_id": USER, "tenant_id": TENANT, "role": "owner", "now": NOW,
    }  # fmt: skip
    args.update(kw)
    return issue_access_token(keys, **args)  # type: ignore[arg-type]


def test_access_token_carries_the_required_claims_and_a_kid() -> None:
    keys = KeyRing.from_secrets(SECRET_A)
    token = _token(keys)
    assert "kid" in jwt.get_unverified_header(token)
    claims = verify_access_token(keys, token, now=NOW)
    assert (claims.sub, claims.tid, claims.role, claims.scope) == (USER, TENANT, "owner", "full")
    assert claims.exp - claims.iat == timedelta(minutes=15)
    assert len(claims.jti) == 32


def test_each_token_has_its_own_jti() -> None:
    keys = KeyRing.from_secrets(SECRET_A)
    a = verify_access_token(keys, _token(keys), now=NOW)
    b = verify_access_token(keys, _token(keys), now=NOW)
    assert a.jti != b.jti


def test_expiry_uses_the_injected_clock() -> None:
    keys = KeyRing.from_secrets(SECRET_A)
    token = _token(keys)
    verify_access_token(keys, token, now=NOW + timedelta(minutes=14))
    with pytest.raises(TokenError, match="expired"):
        verify_access_token(keys, token, now=NOW + timedelta(minutes=15))


def test_a_token_from_the_future_is_rejected() -> None:
    keys = KeyRing.from_secrets(SECRET_A)
    token = _token(keys, now=NOW + timedelta(hours=1))
    with pytest.raises(TokenError, match="future"):
        verify_access_token(keys, token, now=NOW)


def test_wrong_key_is_rejected() -> None:
    token = _token(KeyRing.from_secrets(SECRET_A))
    with pytest.raises(TokenError):
        verify_access_token(KeyRing.from_secrets(SECRET_B), token, now=NOW)


def test_tampered_payload_is_rejected() -> None:
    keys = KeyRing.from_secrets(SECRET_A)
    head, body, sig = _token(keys).split(".")
    padded = body + "=" * (-len(body) % 4)
    claims = json.loads(base64.urlsafe_b64decode(padded))
    claims["tid"] = str(OTHER)  # try to hop into another tenant
    forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    with pytest.raises(TokenError):
        verify_access_token(keys, f"{head}.{forged}.{sig}", now=NOW)


def test_alg_none_and_foreign_algorithms_are_rejected() -> None:
    keys = KeyRing.from_secrets(SECRET_A)
    ts = int(NOW.timestamp())
    claims = {
        "sub": str(USER), "tid": str(TENANT), "role": "owner", "scope": "full",
        "jti": "x", "iat": ts, "exp": ts + 600,
    }  # fmt: skip
    unsigned = jwt.encode(claims, key="", algorithm="none")
    with pytest.raises(TokenError, match="algorithm"):
        verify_access_token(keys, unsigned, now=NOW)
    hs512 = jwt.encode(claims, SECRET_A, algorithm="HS512", headers={"kid": "x"})
    with pytest.raises(TokenError, match="algorithm"):
        verify_access_token(keys, hs512, now=NOW)


def test_missing_claims_are_rejected() -> None:
    keys = KeyRing.from_secrets(SECRET_A)
    from stocksense_security.tokens import _kid

    bare = jwt.encode(
        {"sub": str(USER), "exp": int(NOW.timestamp()) + 600},
        SECRET_A,
        algorithm="HS256",
        headers={"kid": _kid(SECRET_A)},
    )
    with pytest.raises(TokenError):
        verify_access_token(keys, bare, now=NOW)


def test_garbage_is_rejected_without_raising_anything_else() -> None:
    keys = KeyRing.from_secrets(SECRET_A)
    for junk in ("", "abc", "a.b.c", "....", "x" * 500):
        with pytest.raises(TokenError):
            verify_access_token(keys, junk, now=NOW)


def test_key_rotation_has_an_overlap_window_then_retires_the_old_key() -> None:
    old = KeyRing.from_secrets(SECRET_A)
    token_signed_with_old = _token(old)
    rotated = KeyRing.from_secrets(SECRET_B, retired=[SECRET_A])
    # during the overlap, old tokens still verify and new ones are signed with the new key
    assert verify_access_token(rotated, token_signed_with_old, now=NOW).sub == USER
    new_token = _token(rotated)
    assert (
        jwt.get_unverified_header(new_token)["kid"]
        != jwt.get_unverified_header(token_signed_with_old)["kid"]
    )
    # after the overlap, the old key is dropped and its tokens stop working
    retired_for_good = KeyRing.from_secrets(SECRET_B)
    with pytest.raises(TokenError, match="unknown signing key"):
        verify_access_token(retired_for_good, token_signed_with_old, now=NOW)
    assert verify_access_token(retired_for_good, new_token, now=NOW).sub == USER


def test_revoked_tokens_are_rejected() -> None:
    keys = KeyRing.from_secrets(SECRET_A)
    token = _token(keys)
    jti = verify_access_token(keys, token, now=NOW).jti
    with pytest.raises(TokenError, match="revoked"):
        verify_access_token(keys, token, now=NOW, is_revoked=lambda j: j == jti)
    verify_access_token(keys, token, now=NOW, is_revoked=lambda j: False)


def test_weak_signing_secrets_are_refused() -> None:
    with pytest.raises(ValueError):
        KeyRing.from_secrets("too short")
    with pytest.raises(ValueError):
        KeyRing.from_secrets(SECRET_A, retired=["short"])


# ------------------------------------------------------------------------------ refresh tokens


def test_refresh_tokens_are_random_opaque_and_stored_hashed() -> None:
    a, b = new_refresh_token(), new_refresh_token()
    assert a.token != b.token and a.token.startswith("rt_")
    assert a.token_hash == hash_refresh_token(a.token) and a.token not in a.token_hash
    assert refresh_token_matches(a.token, a.token_hash)
    assert not refresh_token_matches(b.token, a.token_hash)


# ------------------------------------------------------------------------------ envelope encryption


def _custodian(events: list[UnwrapEvent] | None = None) -> KeyCustodian:
    return KeyCustodian.from_base64(
        generate_master_key(), on_unwrap=(events.append if events is not None else None)
    )


def test_a_credential_round_trips_for_its_tenant_and_purpose() -> None:
    custodian = _custodian()
    wrapped = custodian.new_tenant_key(TENANT)
    key = custodian.unwrap(TENANT, wrapped, reason="connect broker")
    sealed = seal_credential(key, TENANT, wrapped.version, "totp-secret", purpose="broker:angelone")
    assert b"totp-secret" not in sealed.ciphertext
    assert open_credential(key, TENANT, sealed, purpose="broker:angelone") == "totp-secret"


def test_ciphertext_is_randomised() -> None:
    custodian = _custodian()
    wrapped = custodian.new_tenant_key(TENANT)
    key = custodian.unwrap(TENANT, wrapped, reason="test")
    a = seal_credential(key, TENANT, 1, "same", purpose="p")
    b = seal_credential(key, TENANT, 1, "same", purpose="p")
    assert a.ciphertext != b.ciphertext


def test_a_wrapped_key_cannot_be_unwrapped_for_another_tenant() -> None:
    custodian = _custodian()
    wrapped = custodian.new_tenant_key(TENANT)
    with pytest.raises(DecryptionError):
        custodian.unwrap(OTHER, wrapped, reason="copy the row to another tenant")


def test_a_credential_cannot_be_opened_for_another_tenant_or_purpose() -> None:
    custodian = _custodian()
    wrapped = custodian.new_tenant_key(TENANT)
    key = custodian.unwrap(TENANT, wrapped, reason="test")
    sealed = seal_credential(key, TENANT, 1, "secret", purpose="broker:angelone")
    with pytest.raises(DecryptionError):
        open_credential(key, OTHER, sealed, purpose="broker:angelone")
    with pytest.raises(DecryptionError):
        open_credential(key, TENANT, sealed, purpose="broker:kite")


def test_tampering_is_detected() -> None:
    custodian = _custodian()
    wrapped = custodian.new_tenant_key(TENANT)
    key = custodian.unwrap(TENANT, wrapped, reason="test")
    sealed = seal_credential(key, TENANT, 1, "secret", purpose="p")
    flipped = bytearray(sealed.ciphertext)
    flipped[-1] ^= 1
    with pytest.raises(DecryptionError):
        open_credential(key, TENANT, SealedCredential(1, bytes(flipped)), purpose="p")
    with pytest.raises(DecryptionError):
        open_credential(key, TENANT, SealedCredential(1, b"short"), purpose="p")
    broken = WrappedKey(wrapped.version, wrapped.blob[:-1] + bytes([wrapped.blob[-1] ^ 1]))
    with pytest.raises(DecryptionError):
        custodian.unwrap(TENANT, broken, reason="test")


def test_a_different_master_key_cannot_unwrap() -> None:
    wrapped = _custodian().new_tenant_key(TENANT)
    with pytest.raises(DecryptionError):
        _custodian().unwrap(TENANT, wrapped, reason="wrong master key")


def test_every_unwrap_needs_a_reason_and_is_reported() -> None:
    events: list[UnwrapEvent] = []
    custodian = _custodian(events)
    wrapped = custodian.new_tenant_key(TENANT)
    with pytest.raises(ValueError):
        custodian.unwrap(TENANT, wrapped, reason="  ")
    assert events == []
    custodian.unwrap(TENANT, wrapped, reason="place order")
    assert events == [UnwrapEvent(TENANT, wrapped.version, "place order")]


def test_a_failed_unwrap_is_not_reported_as_a_use() -> None:
    events: list[UnwrapEvent] = []
    custodian = _custodian(events)
    wrapped = custodian.new_tenant_key(TENANT)
    with pytest.raises(DecryptionError):
        custodian.unwrap(OTHER, wrapped, reason="attempt")
    assert events == []


def test_key_material_never_appears_in_repr() -> None:
    custodian = _custodian()
    key = custodian.unwrap(TENANT, custodian.new_tenant_key(TENANT), reason="test")
    assert repr(key) == "DataKey(<redacted>)"


def test_the_master_key_must_be_32_bytes() -> None:
    with pytest.raises(ValueError):
        KeyCustodian(b"short")


def test_totp_is_deterministic_for_a_given_time_and_changes_with_it() -> None:
    from stocksense_security import totp_code

    secret = "JBSWY3DPEHPK3PXP"
    a = totp_code(secret, NOW)
    assert a == totp_code(secret, NOW) and len(a) == 6 and a.isdigit()
    assert totp_code(secret, NOW + timedelta(seconds=30)) != a


def test_the_vault_round_trips_and_rejects_the_wrong_key_or_tampering() -> None:
    from stocksense_security import Vault, generate_vault_key

    vault = Vault(generate_vault_key())
    blob = vault.encrypt("access-token")
    assert vault.decrypt(blob) == "access-token"
    with pytest.raises(DecryptionError):
        Vault(generate_vault_key()).decrypt(blob)
    with pytest.raises(DecryptionError):
        vault.decrypt(blob[:-2] + b"xx")
