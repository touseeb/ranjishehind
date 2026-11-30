from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Ranjish-e-Hind"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    SECRET_KEY: str = "dev-secret-key-32-characters-long-minimum-ranjish"
    SERVER_HOST: str = "0.0.0.0"
    SERVER_PORT: int = 8000
    TIMEZONE: str = "Asia/Kolkata"

    DATABASE_URL: str = "sqlite+aiosqlite:///./ranjish.db"
    REDIS_URL: str = "redis://localhost:6379/0"

    # Gemini API Configuration
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"


settings = Settings()
