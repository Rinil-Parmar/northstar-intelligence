from __future__ import annotations

import os

import fakeredis
import pytest
from fastapi.testclient import TestClient
from northstar_contracts import identity
from northstar_contracts.identity import HEADER, sign
from sqlalchemy import text

from lighthouse_control.config import Settings
from lighthouse_control.db import init_db, make_engine, make_session_factory

# Some tests sign their users once, when they are imported. A slow full run must not outlast that signature.
identity.TTL_SECONDS = 3600


@pytest.fixture(autouse=True)
def signed_in(monkeypatch):
    """Every TestClient calls as a Compliance user, unless a request brings its own identity."""
    original = TestClient.__init__

    def init(self, *args, **kwargs) -> None:
        original(self, *args, **kwargs)
        self.headers.setdefault(HEADER, sign("compliance@northstar.test", ["Compliance"]))

    monkeypatch.setattr(TestClient, "__init__", init)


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
        conn.execute(text("TRUNCATE lh_audit_log, lh_audit_head, model_registry, guardrail_rule, kill_switch, "
                          "control_change, model_test"))
    engine.dispose()


@pytest.fixture()
def redis_client():
    return fakeredis.FakeRedis(decode_responses=True)
