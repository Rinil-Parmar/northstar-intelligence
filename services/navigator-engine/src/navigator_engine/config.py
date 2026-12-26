"""Service settings. Navigator reaches the other pillars only over HTTP, at these base URLs."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    harbour_base_url: str = "http://localhost:8001"
    lighthouse_base_url: str = "http://localhost:8002"
    database_url: str = "postgresql+psycopg://northstar:northstar@localhost:5432/northstar"


@lru_cache
def get_settings() -> Settings:
    return Settings()
