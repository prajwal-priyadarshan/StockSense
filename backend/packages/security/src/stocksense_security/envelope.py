"""Envelope encryption for per-tenant secrets (ADR-0015).

A platform master key wraps one random data key per tenant (AES-256-GCM). Tenant credentials are
encrypted with that tenant's data key. Both layers bind the tenant id as associated data, so a
wrapped key or a ciphertext copied to another tenant's row fails to decrypt rather than leaking.

Crypto-shredding: delete a tenant's wrapped key and everything encrypted under it, including
copies in backups and append-only records, is unrecoverable.

Every unwrap needs a reason and is reported to `on_unwrap`, so key use is auditable. By policy only
the tenant service unwraps (tests/unit/test_crypto_boundary.py).
"""

from __future__ import annotations

import base64
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

KEY_BYTES = 32
NONCE_BYTES = 12


class DecryptionError(Exception):
    """Wrong key, wrong tenant, wrong context or tampered data. Deliberately uninformative."""


def generate_master_key() -> str:
    """A new master key, base64 encoded, for the operator to store outside the database."""
    return base64.b64encode(os.urandom(KEY_BYTES)).decode()


@dataclass(frozen=True)
class WrappedKey:
    version: int
    blob: bytes


@dataclass(frozen=True)
class UnwrapEvent:
    tenant_id: uuid.UUID
    key_version: int
    reason: str


class DataKey:
    """A tenant's unwrapped data key. Hold it only as long as one operation needs it."""

    def __init__(self, key: bytes) -> None:
        self._aead = AESGCM(key)

    def encrypt(self, plaintext: bytes, *, context: bytes) -> bytes:
        nonce = os.urandom(NONCE_BYTES)
        return nonce + self._aead.encrypt(nonce, plaintext, context)

    def decrypt(self, blob: bytes, *, context: bytes) -> bytes:
        if len(blob) <= NONCE_BYTES:
            raise DecryptionError("ciphertext too short")
        try:
            return self._aead.decrypt(blob[:NONCE_BYTES], blob[NONCE_BYTES:], context)
        except InvalidTag as exc:
            raise DecryptionError("decryption failed") from exc

    def __repr__(self) -> str:
        return "DataKey(<redacted>)"


def _wrap_context(tenant_id: uuid.UUID, version: int) -> bytes:
    return f"tenant-data-key|{tenant_id}|v{version}".encode()


class KeyCustodian:
    def __init__(
        self,
        master_key: bytes,
        *,
        key_version: int = 1,
        on_unwrap: Callable[[UnwrapEvent], None] | None = None,
    ) -> None:
        if len(master_key) != KEY_BYTES:
            raise ValueError("the master key must be exactly 32 bytes")
        self._master = AESGCM(master_key)
        self._version = key_version
        self._on_unwrap = on_unwrap

    @classmethod
    def from_base64(
        cls, encoded: str, *, on_unwrap: Callable[[UnwrapEvent], None] | None = None
    ) -> KeyCustodian:
        return cls(base64.b64decode(encoded), on_unwrap=on_unwrap)

    def new_tenant_key(self, tenant_id: uuid.UUID) -> WrappedKey:
        nonce = os.urandom(NONCE_BYTES)
        blob = nonce + self._master.encrypt(
            nonce, os.urandom(KEY_BYTES), _wrap_context(tenant_id, self._version)
        )
        return WrappedKey(version=self._version, blob=blob)

    def unwrap(self, tenant_id: uuid.UUID, wrapped: WrappedKey, *, reason: str) -> DataKey:
        if not reason.strip():
            raise ValueError("every unwrap needs a reason")
        try:
            raw = self._master.decrypt(
                wrapped.blob[:NONCE_BYTES],
                wrapped.blob[NONCE_BYTES:],
                _wrap_context(tenant_id, wrapped.version),
            )
        except InvalidTag as exc:
            raise DecryptionError("cannot unwrap this key for this tenant") from exc
        if self._on_unwrap is not None:
            self._on_unwrap(UnwrapEvent(tenant_id, wrapped.version, reason))
        return DataKey(raw)


@dataclass(frozen=True)
class SealedCredential:
    key_version: int
    ciphertext: bytes


def seal_credential(
    key: DataKey, tenant_id: uuid.UUID, key_version: int, plaintext: str, *, purpose: str
) -> SealedCredential:
    """Encrypt a credential for one tenant and purpose (for example `broker:angelone`)."""
    context = f"credential|{tenant_id}|{purpose}".encode()
    return SealedCredential(key_version, key.encrypt(plaintext.encode(), context=context))


def open_credential(
    key: DataKey, tenant_id: uuid.UUID, sealed: SealedCredential, *, purpose: str
) -> str:
    context = f"credential|{tenant_id}|{purpose}".encode()
    return key.decrypt(sealed.ciphertext, context=context).decode()


__all__ = [
    "DataKey",
    "DecryptionError",
    "KeyCustodian",
    "SealedCredential",
    "UnwrapEvent",
    "WrappedKey",
    "generate_master_key",
    "open_credential",
    "seal_credential",
]
