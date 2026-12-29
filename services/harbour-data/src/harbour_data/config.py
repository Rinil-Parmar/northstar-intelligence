"""Service settings, read from the environment (and a local .env if present)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    # Local addresses are 127.0.0.1 and not localhost: on Windows that name adds 2 seconds to a new connection.
    # SQLAlchemy URL for the Harbour Postgres (pgvector) instance.
    database_url: str = "postgresql+psycopg://northstar:northstar@127.0.0.1:5432/northstar"
    # Fernet key for reversible tokenization. Must be set in real environments.
    vault_encryption_key: str = ""
    # Reject documents older than this many days (freshness gate).
    freshness_max_age_days: int = 3650
    # LiteLLM proxy for embeddings. Embeddings are inference, so they route here, never a provider SDK.
    litellm_base_url: str = "http://127.0.0.1:4000"
    # Authenticate to the proxy with the master key; LITELLM_API_KEY overrides it if set.
    litellm_api_key: str = Field(
        default="", validation_alias=AliasChoices("LITELLM_API_KEY", "LITELLM_MASTER_KEY")
    )
    embedding_model: str = "text-embedding-3-small"
    # Lighthouse checks every document for hidden instructions before it is stored.
    lighthouse_base_url: str = "http://127.0.0.1:8002"


@lru_cache
def get_settings() -> Settings:
    return Settings()
