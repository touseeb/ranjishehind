import os
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Ranjish-e-Hind"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    SECRET_KEY: str = "dev-secret-key-32-characters-long-minimum-ranjish"
    SERVER_HOST: str = "0.0.0.0"
    SERVER_PORT: int = 8000
    TIMEZONE: str = "Asia/Kolkata"

    # Vercel's Neon integration requires a prefix; it is connected with prefix NEON
    DATABASE_URL: str = Field(
        default="sqlite+aiosqlite:///./ranjish.db",
        validation_alias=AliasChoices("DATABASE_URL", "NEON_DATABASE_URL"),
    )
    REDIS_URL: str = "redis://localhost:6379/0"

    # Cron & Automation Security
    CRON_SECRET: str | None = None
    REQUIRE_HUMAN_APPROVAL: bool = False
    CRON_MAX_RETRIES: int = 3

    # Persistent PDF Storage ('auto', 'vercel_blob', 's3', 'local')
    STORAGE_BACKEND: str = "auto"
    # Older Vercel Blob stores inject BLOB_READ_WRITE_TOKEN; newer ones inject BLOB_STORE_ID and use the request's OIDC token
    VERCEL_BLOB_READ_WRITE_TOKEN: str | None = Field(
        default=None,
        validation_alias=AliasChoices("VERCEL_BLOB_READ_WRITE_TOKEN", "BLOB_READ_WRITE_TOKEN"),
    )
    BLOB_STORE_ID: str | None = None
    S3_BUCKET: str | None = None
    S3_ENDPOINT_URL: str | None = None
    S3_ACCESS_KEY_ID: str | None = None
    S3_SECRET_ACCESS_KEY: str | None = None
    S3_REGION: str = "auto"
    S3_PUBLIC_BASE_URL: str | None = None

    # Gemini API Configuration
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    # Google AI Studio free tier allows 15 requests/minute; raise this on a paid tier
    GEMINI_REQUESTS_PER_MINUTE: int = 14


settings = Settings()
IS_PRODUCTION = settings.ENVIRONMENT == "production" or bool(os.environ.get("VERCEL"))

# The default and the .env.example placeholder are public in the repo; anyone could forge admin JWTs with them.
if IS_PRODUCTION and settings.SECRET_KEY.startswith(("dev-secret-key", "change-me")):
    raise RuntimeError("SECRET_KEY must be set to a private random value in production.")
