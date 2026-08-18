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

    REDDIT_DEFAULT_SUBREDDITS: str = "stocks,investing,wallstreetbets"
    REDDIT_USER_AGENT: str = "StockSenseAI/1.0"

    NEWS_USER_AGENT: str = "StockSenseAI/1.0"

    LLM_MODEL: str = "llama-3.1-70b-versatile"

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
