from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=True, env_file=".env", extra="ignore")

    API_V1_STR: str = "/api/v1"
    BACKEND_CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    DATABASE_URL: str | None = None
    SQLITE_URL: str = "sqlite:///./stocknow.db"

    GROQ_API_KEY: str | None = None
    FINNHUB_API_KEY: str | None = None

    # Supabase Auth. SUPABASE_URL alone is enough for current projects (the
    # backend fetches the public JWKS from it). Older projects that still sign
    # with the legacy shared secret should set SUPABASE_JWT_SECRET instead.
    SUPABASE_URL: str | None = None
    SUPABASE_JWT_SECRET: str | None = None

    # When false (default) an unconfigured Supabase simply leaves the gated
    # endpoints open, so the project still runs locally without an account.
    # Set true in production to fail loudly instead of silently serving them.
    AUTH_REQUIRED: bool = False

    REDDIT_DEFAULT_SUBREDDITS: str = "stocks,investing,wallstreetbets"
    REDDIT_USER_AGENT: str = "StockSenseAI/1.0"

    NEWS_USER_AGENT: str = "StockSenseAI/1.0"

    LLM_MODEL: str = "openai/gpt-oss-120b"

    STOCK_UNIVERSE: list[str] = [
        "TCS.NS",
        "RELIANCE.NS",
        "HDFCBANK.NS",
        "INFY.NS",
        "ICICIBANK.NS",
        "LT.NS",
        "SBIN.NS",
        "ITC.NS",
        "AXISBANK.NS",
        "SUNPHARMA.NS",
        "ADANIENT.NS",
        "BHARTIARTL.NS",
    ]


settings = Settings()
