from __future__ import annotations

import hashlib
import os
import re

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from northstar_contracts import DocumentScanResult
from northstar_contracts.identity import HEADER, sign
from sqlalchemy import text

from harbour_data.config import Settings
from harbour_data.db import init_db, make_engine, make_session_factory
from harbour_data.document_scan import LighthouseScanner
from harbour_data.rbac import ALLOWED_ROLES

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


@pytest.fixture(autouse=True)
def signed_in(monkeypatch):
    """Every TestClient calls as a user with every role, unless a request brings its own identity."""
    original = TestClient.__init__

    def init(self, *args, **kwargs) -> None:
        original(self, *args, **kwargs)
        self.headers.setdefault(HEADER, sign("lead@northstar.test", sorted(ALLOWED_ROLES)))

    monkeypatch.setattr(TestClient, "__init__", init)


@pytest.fixture(autouse=True)
def scan_allows(monkeypatch):
    """Lighthouse is not running in these tests, so its document scan passes unless a test replaces it."""
    monkeypatch.setattr(LighthouseScanner, "scan", lambda *_: DocumentScanResult(decision="allow", reasons=[]))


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
        conn.execute(text("TRUNCATE pii_vault, vault_source, audit_log, audit_head, doc_registry, chunks"))
    engine.dispose()
