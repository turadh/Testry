"""Settings read from the environment and the repository .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://testpilot:testpilot_dev@127.0.0.1:5433/testpilot"
    jwt_secret: str = "dev-only-secret-change-before-any-shared-use"
    jwt_expire_hours: int = 12
    cors_origins: str = "http://127.0.0.1:5174"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
