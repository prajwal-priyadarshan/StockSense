from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=True, env_file=".env")

    API_V1_STR: str = "/api/v1"
    BACKEND_CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    DATABASE_URL: str | None = None
    SQLITE_URL: str = "sqlite:///./stocknow.db"

    ANTHROPIC_API_KEY: str | None = None
    FINNHUB_API_KEY: str | None = None

    REDDIT_CLIENT_ID: str | None = None
    REDDIT_CLIENT_SECRET: str | None = None
    REDDIT_USER_AGENT: str = "StockBot/1.0"

    NEWS_USER_AGENT: str = "StockSenseAI/1.0"
    USE_PLAYWRIGHT: bool = False

    STOCK_UNIVERSE: list[str] = ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN"]


settings = Settings()
