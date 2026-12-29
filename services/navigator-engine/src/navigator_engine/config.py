"""Service settings. Navigator reaches the other pillars only over HTTP, at these base URLs."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Local addresses are 127.0.0.1 and not localhost: on Windows that name adds 2 seconds to a new connection.
    harbour_base_url: str = "http://127.0.0.1:8001"
    lighthouse_base_url: str = "http://127.0.0.1:8002"
    database_url: str = "postgresql+psycopg://northstar:northstar@127.0.0.1:5432/northstar"


@lru_cache
def get_settings() -> Settings:
    return Settings()
