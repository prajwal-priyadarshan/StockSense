from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    MONGODB_URL: str = "mongodb://localhost:27017/stocksensedb"
    OPENAI_API_KEY: str = "your_openai_api_key_here"

    class Config:
        env_file = ".env"

settings = Settings()
