from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from northstar_contracts import InferenceResponse, SearchHit, identity
from northstar_contracts.identity import HEADER, sign
from sqlalchemy import text

from navigator_engine import checkpoints
from navigator_engine.config import Settings
from navigator_engine.db import init_db, make_engine, make_session_factory

# Some tests sign their users once, when they are imported. A slow full run must not outlast that signature.
identity.TTL_SECONDS = 3600

ROLES = ["Compliance", "Risk", "Wealth"]


@pytest.fixture(autouse=True)
def signed_in(monkeypatch):
    """Every TestClient calls as a user with every role, unless a request brings its own identity."""
    original = TestClient.__init__

    def init(self, *args, **kwargs) -> None:
        original(self, *args, **kwargs)
        self.headers.setdefault(HEADER, sign("lead@northstar.test", ROLES))

    monkeypatch.setattr(TestClient, "__init__", init)


@pytest.fixture(autouse=True)
def close_pools(monkeypatch):
    """Every create_app opens a pool for paused agent runs. Left open, a full run uses up Postgres."""
    opened = []

    class Pool(checkpoints.ConnectionPool):
        def __init__(self, *args, **kwargs) -> None:
            super().__init__(*args, **kwargs)
            opened.append(self)

    monkeypatch.setattr(checkpoints, "ConnectionPool", Pool)
    yield
    for pool in opened:
        pool.close()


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
        conn.execute(
            text(
                "TRUNCATE nav_notebook, nav_notebook_message, nav_agent_run, nav_page, nav_page_version, "
                "nav_page_log, nav_page_log_head, nav_credit_review, nav_credit_log, nav_credit_log_head, "
                "nav_credit_memo, nav_credit_question, nav_ai_edit"
            )
        )
        for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
            if conn.scalar(text("SELECT to_regclass(:t)"), {"t": table}):  # created by create_app
                conn.execute(text(f"TRUNCATE {table}"))
    engine.dispose()


@pytest.fixture
def sample_hits() -> list[SearchHit]:
    return [
        SearchHit(
            doc_id="policy-1",
            chunk_index=0,
            content="The wire transfer limit is fifty thousand dollars per day.",
            score=0.92,
        ),
        SearchHit(
            doc_id="policy-1",
            chunk_index=1,
            content="Transfer limits are reviewed annually by the Risk team.",
            score=0.41,
        ),
    ]


@pytest.fixture
def ok_response() -> InferenceResponse:
    return InferenceResponse(
        trace_id="trace-xyz",
        model_id="gpt-4o",
        content="The limit is fifty thousand dollars per day [1].",
        decision="allow",
        cost_estimate=0.0021,
    )


@pytest.fixture
def agent_response(ok_response) -> InferenceResponse:
    """An agent's answer that lets the run finish alone."""
    return ok_response.model_copy(update={"content": f"{ok_response.content}\nVERDICT: WITHIN"})
