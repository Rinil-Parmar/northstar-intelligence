from __future__ import annotations

import os

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text

from harbour_data.config import Settings
from harbour_data.db import init_db, make_engine, make_session_factory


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
        conn.execute(text("TRUNCATE pii_vault, audit_log, doc_registry"))
    engine.dispose()
