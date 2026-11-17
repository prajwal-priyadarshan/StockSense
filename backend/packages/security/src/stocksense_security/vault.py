"""A single-key authenticated vault for local secrets at rest (for example the cached broker access
token on the machine that runs the tick ingestor). Not for tenant data: that uses envelope
encryption (`envelope.py`), which binds ciphertext to a tenant.
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken

from stocksense_security.envelope import DecryptionError


def generate_vault_key() -> bytes:
    return Fernet.generate_key()


class Vault:
    def __init__(self, key: bytes) -> None:
        self._fernet = Fernet(key)

    def encrypt(self, plaintext: str) -> bytes:
        return self._fernet.encrypt(plaintext.encode("utf-8"))

    def decrypt(self, encrypted: bytes) -> str:
        try:
            return self._fernet.decrypt(encrypted).decode("utf-8")
        except InvalidToken as exc:
            raise DecryptionError("decryption failed") from exc
