"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Ghost Paper"
    APP_VERSION: str = "1.0.0"

    # MySQL is the primary and only configured production database.
    DATABASE_URL: str = (
        "mysql+pymysql://ghostpaper:ghostpaper_dev_password@localhost:3306/ghostpaper"
    )

    JWT_SECRET_KEY: str = "dev-only-jwt-secret-change-before-production-32bytes"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 720

    # Master secret used to derive wrapping keys for trustee keys and time-release secrets.
    SERVER_MASTER_KEY: str = "dev-only-server-master-key-change-before-production"

    # Optional 32-byte base64 seeds for deterministic authority keys across restarts.
    AUTHORITY_SIGNING_SEED_B64: str = ""
    AUDIT_CHECKPOINT_SEED_B64: str = ""
    TIME_RELEASE_KEY_SEED_B64: str = ""

    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:8080,http://127.0.0.1:5173"
    TIME_RELEASE_SIMULATION_ALLOWED: bool = True

    # Celery & Redis background task settings
    CELERY_ENABLED: bool = True
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"
    CELERY_BEAT_INTERVAL_SECONDS: int = 15

    # Outgoing SMTP / Mailpit settings
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_USE_TLS: bool = False
    MAIL_FROM: str = "noreply@ghostpaper.local"

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
