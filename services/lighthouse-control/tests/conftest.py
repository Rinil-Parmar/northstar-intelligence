from __future__ import annotations

import os

import fakeredis
import pytest
from sqlalchemy import text

from lighthouse_control.config import Settings
from lighthouse_control.db import init_db, make_engine, make_session_factory


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(
        database_url=os.environ.get(
            "DATABASE_URL", "postgresql+psycopg://northstar:northstar@localhost:5432/northstar"
        )
    )


@pytest.fixture()
def session_factory(settings: Settings):
    engine = make_engine(settings.database_url)
    init_db(engine)
    factory = make_session_factory(engine)
    yield factory
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE lh_audit_log, model_registry, guardrail_rule, kill_switch"))
    engine.dispose()


@pytest.fixture()
def redis_client():
    return fakeredis.FakeRedis(decode_responses=True)
