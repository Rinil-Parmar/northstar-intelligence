"""Service settings, read from the environment (and a local .env if present)."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # SQLAlchemy URL for the Harbour Postgres (pgvector) instance.
    database_url: str = "postgresql+psycopg://northstar:northstar@localhost:5432/northstar"
    # Fernet key for reversible tokenization. Must be set in real environments.
    vault_encryption_key: str = ""
    # Reject documents older than this many days (freshness gate).
    freshness_max_age_days: int = 3650
    # LiteLLM proxy for embeddings. Embeddings are inference, so they route here, never a provider SDK.
    litellm_base_url: str = "http://localhost:4000"
    litellm_api_key: str = ""
    embedding_model: str = "text-embedding-3-small"


@lru_cache
def get_settings() -> Settings:
    return Settings()
