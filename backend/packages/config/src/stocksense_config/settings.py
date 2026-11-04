"""Typed application settings, loaded from the environment and `.env` (TRD §4, PHASE-01 §6.2.1).

Field names mirror `.env.example` exactly (case-insensitively) — extend both together. Secrets use
`pydantic.SecretStr` so they never appear in `repr()`/`str()`, and therefore never leak through the
JSON logger's `default=str` fallback (`stocksense_observability.logging`).
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import SecretStr, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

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
    # Price per million tokens. The budget hard stop can only work with a price, so set these to
    # the provider's rate; a free provider leaves them at zero.
    llm_price_input_per_million_usd: float = 0.0
    llm_price_output_per_million_usd: float = 0.0
    temporal_namespace: str = "default"

    langfuse_public_key: str | None = None
    langfuse_secret_key: SecretStr | None = None
    otel_exporter_otlp_traces_endpoint: str = "http://localhost:4318/v1/traces"

    # News Scout (PHASE-05 §6.2): no default feed - polling a feed you haven't checked the terms
    # of is a rights question this package cannot answer for you (see stocksense_news_scout's
    # package docstring for why Google News' RSS specifically is not wired in as a default).
    news_scout_feed_url: str | None = None
    news_scout_source_name: str = "rss"

    gateway_jwt_secret: SecretStr = SecretStr("dev-only-insecure-secret-change-me")
    gateway_login_password: SecretStr = SecretStr("dev-only-insecure-password-change-me")

    push_conflation_ms: int = 250

    @computed_field(repr=False)  # type: ignore[prop-decorator]
    @property
    def postgres_dsn(self) -> str:
        password = self.postgres_password.get_secret_value()
        return (
            f"postgresql://{self.postgres_user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )
