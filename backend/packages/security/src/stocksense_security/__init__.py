"""StockSense security package: the only place a crypto library is imported (ADR-0014, ADR-0015)."""

from stocksense_security.envelope import (
    DataKey,
    DecryptionError,
    KeyCustodian,
    SealedCredential,
    UnwrapEvent,
    WrappedKey,
    generate_master_key,
    open_credential,
    seal_credential,
)
from stocksense_security.passwords import hash_password, needs_rehash, verify_password
from stocksense_security.tokens import (
    AccessClaims,
    KeyRing,
    RefreshToken,
    TokenError,
    hash_refresh_token,
    issue_access_token,
    new_refresh_token,
    refresh_token_matches,
    verify_access_token,
)
from stocksense_security.totp import totp_code
from stocksense_security.vault import Vault, generate_vault_key

__all__ = [
    "AccessClaims",
    "DataKey",
    "DecryptionError",
    "KeyCustodian",
    "KeyRing",
    "RefreshToken",
    "SealedCredential",
    "TokenError",
    "Vault",
    "UnwrapEvent",
    "WrappedKey",
    "generate_master_key",
    "generate_vault_key",
    "hash_password",
    "hash_refresh_token",
    "issue_access_token",
    "needs_rehash",
    "new_refresh_token",
    "open_credential",
    "refresh_token_matches",
    "seal_credential",
    "totp_code",
    "verify_access_token",
    "verify_password",
]
