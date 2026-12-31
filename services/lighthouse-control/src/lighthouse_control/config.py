"""Service settings, read from the environment (and a local .env if present)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    # Local addresses are 127.0.0.1 and not localhost: on Windows that name adds 2 seconds to a new connection.
    database_url: str = "postgresql+psycopg://northstar:northstar@127.0.0.1:5432/northstar"
    redis_url: str = "redis://127.0.0.1:6379/0"
    litellm_base_url: str = "http://127.0.0.1:4000"
    # Authenticate to the proxy with the master key; LITELLM_API_KEY overrides it if set.
    litellm_api_key: str = Field(
        default="", validation_alias=AliasChoices("LITELLM_API_KEY", "LITELLM_MASTER_KEY")
    )
    # Asked for their part of the E-23 evidence, and for nothing else.
    harbour_url: str = "http://127.0.0.1:8001"
    navigator_url: str = "http://127.0.0.1:8003"
    # Token budget for the current period. Spend is measured against this in the control plane so an
    # operator sees how much headroom is left. Tune per environment.
    token_budget: int = 2_000_000
    # Max inference requests per agent per minute. 0 disables the limit. A cheap Redis counter
    # enforces it; if Redis is unreachable the limiter fails open (the budget still holds in Postgres).
    rate_limit_per_min: int = 120
    # Which model does which job. The cheap one does all of them; router.py lists what can be chosen.
    model_answers: str = Field(default="gpt-6-luna", validation_alias="MODEL_ANSWERS")
    model_documents: str = Field(default="gpt-6-luna", validation_alias="MODEL_DOCUMENTS")
    model_safety: str = Field(default="gpt-6-luna", validation_alias="MODEL_SAFETY")


@lru_cache
def get_settings() -> Settings:
    return Settings()
