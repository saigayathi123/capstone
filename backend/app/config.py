"""Application configuration and PostgreSQL settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"
SAMPLES_DIR = DATA_DIR / "samples"
UPLOADS_DIR = DATA_DIR / "uploads"


class Settings(BaseSettings):
    """Typed runtime configuration for FastAPI, PostgreSQL, and self-healing defaults."""

    app_name: str = "Intelligent Incremental Data Pipeline"
    app_version: str = "0.1.0"
    environment: str = "development"

    database_url: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/capstone_pipeline"
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_echo: bool = False

    pipeline_batch_size: int = 10
    max_retry_attempts: int = 4
    base_backoff_seconds: float = 1.0
    max_backoff_seconds: float = 16.0

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
