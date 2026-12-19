import json
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

BASE_DIR = Path(__file__).resolve().parents[2]

_PLACEHOLDER_SECRETS = {
    "",
    "replace_this_with_a_long_random_secret_key",
    "change_this_to_a_long_random_secret_key",
    "secret",
    "changeme",
    "local_dev_secret_key_change_in_production_32chars",
}


class Settings(BaseSettings):
    """Application settings loaded from backend/.env and environment variables."""

    DATABASE_URL: str
    SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    PASSWORD_RESET_EXPIRE_MINUTES: int = 30
    FRONTEND_URL: str = "http://localhost:3000"

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "noreply@lecturetolife.local"
    SMTP_USE_TLS: bool = True

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_FALLBACK_MODELS: list[str] = [
        "gemini-3.1-flash-lite",
        "gemini-3.5-flash",
        "gemini-3.8-flash",
    ]
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    LOCAL_PDF_VISION: bool = False
    OLLAMA_ON_DOCKER_HOST: bool = False

    ENVIRONMENT: str = "development"
    CORS_ORIGINS: list[str] | str = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    RATE_LIMIT_ENABLED: bool = True
    AUTH_RATE_LIMIT_REQUESTS: int = 30
    AUTH_RATE_LIMIT_WINDOW_SECONDS: int = 60

    UPLOAD_DIR: str = "storage/lectures"
    MAX_UPLOAD_SIZE_MB: int = 100
    MAX_LIBRARY_MB: int = 2048
    MAX_EXPANDED_MB: int = 300
    MAX_PDF_PAGES: int = 500
    MAX_EXTRACTED_CHARS: int = 2000000
    AI_REQUESTS_PER_MINUTE: int = 20
    JOB_STALE_MINUTES: int = 45

    CELERY_ENABLED: bool = False
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"
    CELERY_TASK_MAX_RETRIES: int = 2
    CELERY_RETRY_BACKOFF_SECONDS: int = 5
    WHISPER_CLI_PATH: str = ""
    WHISPER_MODEL: str = "base"
    FFMPEG_PATH: str = ""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: list[str] | str) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                return [str(item).strip() for item in parsed if str(item).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return [str(item).strip() for item in value if str(item).strip()]

    @model_validator(mode="after")
    def validate_production_secret(self) -> "Settings":
        self.ENVIRONMENT = self.ENVIRONMENT.strip().lower()
        if self.ENVIRONMENT in {"prod", "production"}:
            self.ENVIRONMENT = "production"
            if (
                self.SECRET_KEY.strip() in _PLACEHOLDER_SECRETS
                or len(self.SECRET_KEY.strip()) < 32
            ):
                raise ValueError(
                    "SECRET_KEY must be a random string of at least 32 characters in production."
                )
            database = make_url(self.DATABASE_URL)
            if database.get_backend_name() != "postgresql" or (database.password or "").casefold() in {
                "postgres", "password", "changeme", "ci_postgres_password"
            }:
                raise ValueError("Use PostgreSQL and replace the development database credentials.")
            if not self.RATE_LIMIT_ENABLED:
                raise ValueError("Enable request limits in production.")
            if not self.CORS_ORIGINS or any(
                url.scheme != "https" or not url.hostname or "*" in url.hostname or url.username is not None
                or url.fragment or url.query or url.path not in ("", "/")
                for url in map(urlsplit, [self.FRONTEND_URL, *self.CORS_ORIGINS])
            ):
                raise ValueError("Production requires explicit HTTPS frontend and CORS origins.")
            if not self.SMTP_HOST.strip() or self.SMTP_FROM_EMAIL.endswith(".local"):
                raise ValueError("Configure a recovery mail host and sender for production.")
        return self

    @property
    def upload_dir_path(self) -> Path:
        configured = Path(self.UPLOAD_DIR)
        if configured.is_absolute():
            return configured
        return (BASE_DIR / configured).resolve()

    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024


settings = Settings()
