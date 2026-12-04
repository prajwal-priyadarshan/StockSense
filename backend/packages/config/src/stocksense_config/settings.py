"""Typed application settings, loaded from the environment and `.env` (TRD §4, PHASE-01 §6.2.1).

Field names mirror `.env.example` exactly (case-insensitively) — extend both together. Secrets use
`pydantic.SecretStr` so they never appear in `repr()`/`str()`, and therefore never leak through the
JSON logger's `default=str` fallback (`stocksense_observability.logging`).
"""

from __future__ import annotations

import uuid
from enum import StrEnum
from pathlib import Path

from pydantic import SecretStr, computed_field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from stocksense_tenancy import Role, TenantContext

_DEV_JWT_SECRET = "dev-only-insecure-secret-change-me"
_DEV_LOGIN_PASSWORD = "dev-only-insecure-password-change-me"


# The repository's `.env` lives at the repo root, but services and make targets run from `backend/`.
# Listing both means the root file is found from any working directory; a `.env` in the current
# directory still wins (later files override earlier ones). Missing files are ignored.
_REPO_ENV_FILE = Path(__file__).resolve().parents[5] / ".env"


class Environment(StrEnum):
    LOCAL = "local"
    REPLAY = "replay"
    PAPER = "paper"
    LIVE = "live"


class ClockMode(StrEnum):
    LIVE = "live"
    REPLAY = "replay"


class MarketDataProvider(StrEnum):
    ANGELONE = "angelone"
    KITE = "kite"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(_REPO_ENV_FILE, ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    stocksense_env: Environment = Environment.LOCAL
    clock_mode: ClockMode = ClockMode.LIVE

    market_data_provider: MarketDataProvider = MarketDataProvider.ANGELONE

    angel_api_key: str | None = None
    angel_client_code: str | None = None
    angel_pin: SecretStr | None = None
    angel_totp_secret: SecretStr | None = None
    # Hosts can be overridden when the official ones are unreachable from a network (see
    # docs/PHASE-02 §14.3). The defaults are the official Angel One endpoints.
    angel_api_root: str = "https://apiconnect.angelone.in"
    angel_ws_root: str = "wss://smartapisocket.angelone.in/smart-stream"

    kite_api_key: str | None = None
    kite_api_secret: SecretStr | None = None
    kite_access_token: SecretStr | None = None

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "stocksense"
    postgres_user: str = "stocksense"
    postgres_password: SecretStr = SecretStr("")
    # Runtime login (REMAINING-WORK A-18). When set, services connect as this role instead of
    # `postgres_user`. It must be `stocksense_api` or `stocksense_worker`
    # (scripts/create_login_roles): neither is a superuser, so row-level security applies.
    # `postgres_user` is then only for migrations. Required outside `local`, where a superuser
    # connection would bypass RLS.
    postgres_runtime_user: str | None = None
    postgres_runtime_password: SecretStr = SecretStr("")

    # The tenant service's own login (`stocksense_tenantsvc`, scripts/create_login_roles) and the
    # platform master key that wraps every tenant's data key (ADR-0015). Both are needed to serve
    # registration and workspace routes; with either unset the gateway runs the single-owner login
    # only. Generate the key with `stocksense_security.generate_master_key()`.
    postgres_tenant_service_user: str = "stocksense_tenantsvc"
    postgres_tenant_service_password: SecretStr = SecretStr("")
    platform_master_key: SecretStr | None = None

    redis_url: str = "redis://localhost:6379/0"

    kafka_bootstrap_servers: str = "localhost:9092"

    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str | None = None
    s3_secret_key: SecretStr | None = None
    s3_bucket: str = "stocksense-dev"

    temporal_address: str = "localhost:7233"

    universe_tier: str = "T2"

    llm_gateway_provider: str | None = None
    llm_daily_budget_usd: float | None = None
    # OpenAI-compatible endpoint. Leave unset to run without a model: answers then use the
    # deterministic template, which is always correct, just plainer.
    llm_base_url: str | None = None
    llm_api_key: SecretStr | None = None
    llm_model: str | None = None
    # Record every model reply to this file, and answer from it when the same question comes
    # again. With `llm_replay` the model is never called: the offline demo.
    llm_record_path: str | None = None
    llm_replay: bool = False
    # Price per million tokens. The budget hard stop can only work with a price, so set these to
    # the provider's rate; a free provider leaves them at zero.
    llm_price_input_per_million_usd: float = 0.0
    llm_price_output_per_million_usd: float = 0.0
    temporal_namespace: str = "default"

    langfuse_public_key: str | None = None
    langfuse_secret_key: SecretStr | None = None
    otel_exporter_otlp_traces_endpoint: str = "http://localhost:4318/v1/traces"
    # Off unless asked for: with no collector running, every span export fails and is logged, which
    # once filled gigabytes of service logs. Start the observability profile and set this to true.
    otel_tracing_enabled: bool = False

    @property
    def tracing_endpoint(self) -> str | None:
        """Where to send traces, or None when tracing is off."""
        return self.otel_exporter_otlp_traces_endpoint if self.otel_tracing_enabled else None

    # Filings and news feeds, written `name|filings-or-news|https-url`, separated by `;`. None by
    # default: whether a publisher allows automated reading is yours to check, feed by feed.
    news_feeds: str | None = None
    # How many new documents the model reads in one pass; the rest wait for the next.
    news_extraction_limit: int = 25

    # Single-user deployment bridge (REMAINING-WORK A-15, A-34): until real registration exists,
    # every request, job and workflow acts for this owner workspace. Migration 0022 seeds it.
    owner_tenant_id: uuid.UUID = uuid.UUID("00000000-0000-0000-0000-00000000de7a")
    owner_user_id: uuid.UUID = uuid.UUID("00000000-0000-0000-0000-000000000001")

    gateway_jwt_secret: SecretStr = SecretStr(_DEV_JWT_SECRET)
    gateway_login_password: SecretStr = SecretStr(_DEV_LOGIN_PASSWORD)
    # Local-only escape hatch: skip login and act as the owner workspace. Ignored outside `local`.
    gateway_auth_disabled: bool = False
    # Retired signing secrets still accepted for verification during a key rotation overlap
    # window (ADR-0014). Remove a secret here once the longest token lifetime has passed.
    gateway_jwt_retired_secrets: list[SecretStr] = []

    push_conflation_ms: int = 250

    @computed_field(repr=False)  # type: ignore[prop-decorator]
    @property
    def postgres_dsn(self) -> str:
        if self.postgres_runtime_user:
            user, password = self.postgres_runtime_user, self.postgres_runtime_password
        else:
            user, password = self.postgres_user, self.postgres_password
        return (
            f"postgresql://{user}:{password.get_secret_value()}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def tenant_service_dsn(self) -> str | None:
        """DSN for the tenant service's pool, or None when it is not configured."""
        password = self.postgres_tenant_service_password.get_secret_value()
        if not password or self.platform_master_key is None:
            return None
        return (
            f"postgresql://{self.postgres_tenant_service_user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @model_validator(mode="after")
    def _runtime_role_outside_local(self) -> Settings:
        if self.stocksense_env in (Environment.PAPER, Environment.LIVE) and not (
            self.postgres_runtime_user and self.postgres_runtime_password.get_secret_value()
        ):
            raise ValueError(
                "POSTGRES_RUNTIME_USER and POSTGRES_RUNTIME_PASSWORD are required in paper and "
                "live: a superuser connection bypasses row-level security"
            )
        return self

    @property
    def auth_disabled(self) -> bool:
        """True only in `local`: the flag is ignored elsewhere, so auth stays on."""
        return self.gateway_auth_disabled and self.stocksense_env is Environment.LOCAL

    @model_validator(mode="after")
    def _no_dev_secrets_outside_local(self) -> Settings:
        """The defaults above exist so `local` works with no setup. They are public in this
        repository, so any other environment must supply its own (REMAINING-WORK A-32)."""
        if self.stocksense_env is Environment.LOCAL:
            return self
        weak = []
        if self.gateway_jwt_secret.get_secret_value() == _DEV_JWT_SECRET:
            weak.append("GATEWAY_JWT_SECRET")
        elif len(self.gateway_jwt_secret.get_secret_value()) < 32:
            weak.append("GATEWAY_JWT_SECRET (needs at least 32 characters)")
        if self.gateway_login_password.get_secret_value() == _DEV_LOGIN_PASSWORD:
            weak.append("GATEWAY_LOGIN_PASSWORD")
        if weak:
            raise ValueError(
                f"{', '.join(weak)} must be set to a private value outside the local environment"
            )
        return self

    def owner_context(self) -> TenantContext:
        """The owner workspace's context, for the single-user bridge. Composition roots call this
        once and pass the result down; nothing below them may build or default a context."""
        return TenantContext(
            tenant_id=self.owner_tenant_id,
            user_id=self.owner_user_id,
            role=Role.OWNER,
            plan="owner",
        )
