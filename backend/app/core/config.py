from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        case_sensitive=True,
        env_file=".env",
    )

    API_V1_STR: str = "/api/v1"
    # BACKEND_CORS_ORIGINS is a JSON-formatted string of origins
    # e.g: '["http://localhost", "http://localhost:4200", "http://localhost:3000"]'
    BACKEND_CORS_ORIGINS: list[str] = ["http://localhost:5173"]
    MONGO_DETAILS: str
    DB_NAME: str
    # LLM configuration
    LLM_PROVIDER: str = "groq"  # "groq" | "openai"
    LLM_MODEL: str = "llama-3.1-70b-versatile"
    GROQ_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None

settings = Settings()
