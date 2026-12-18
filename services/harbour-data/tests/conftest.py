from __future__ import annotations

import hashlib
import os
import re

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text

from harbour_data.config import Settings
from harbour_data.db import init_db, make_engine, make_session_factory

_EMBEDDING_DIM = 1536


def _bow(text_value: str, dim: int = _EMBEDDING_DIM) -> list[float]:
    """Deterministic bag-of-words vector: cosine tracks shared tokens, so ranking is testable offline."""
    vec = [0.0] * dim
    for token in re.findall(r"\w+", text_value.lower()):
        bucket = int(hashlib.sha256(token.encode()).hexdigest(), 16) % dim
        vec[bucket] += 1.0
    norm = sum(x * x for x in vec) ** 0.5 or 1.0
    return [x / norm for x in vec]


class _FakeEmbed:
    def embed(self, texts: list[str]) -> list[list[float]]:
        return [_bow(t) for t in texts]


@pytest.fixture()
def fake_embed() -> _FakeEmbed:
    return _FakeEmbed()


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(
        database_url=os.environ.get(
            "DATABASE_URL", "postgresql+psycopg://northstar:northstar@localhost:5432/northstar"
        ),
        vault_encryption_key=os.environ.get("VAULT_ENCRYPTION_KEY") or Fernet.generate_key().decode(),
    )


@pytest.fixture()
def session_factory(settings: Settings):
    engine = make_engine(settings.database_url)
    init_db(engine)
    factory = make_session_factory(engine)
    yield factory
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE pii_vault, audit_log, doc_registry, chunks"))
    engine.dispose()
