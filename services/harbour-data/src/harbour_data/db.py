"""Database models and helpers for Harbour (Postgres via SQLAlchemy)."""

from __future__ import annotations

from datetime import datetime

from northstar_contracts.audit_chain import AuditChain
from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, Integer, LargeBinary, String, Text, create_engine, func, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

EMBEDDING_DIM = 1536


class Base(DeclarativeBase):
    pass


class PiiVaultEntry(Base):
    """A reversible PII token. The original value is stored encrypted at rest."""

    __tablename__ = "pii_vault"

    token: Mapped[str] = mapped_column(String(80), primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(40))
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class VaultSource(Base):
    """Which document each token was issued for, and who may see that document.

    Written only when a real value is vaulted. A token that merely appears in some other document's text
    is not listed here, so quoting a token never gives anyone the right to unmask it."""

    __tablename__ = "vault_source"

    token: Mapped[str] = mapped_column(String(80), primary_key=True)
    doc_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    entitlements: Mapped[str] = mapped_column(String(256))


class AuditLog(Base):
    """Append-only audit trail. Never updated or deleted in code (OSFI E-23)."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trace_id: Mapped[str] = mapped_column(String(64), index=True)
    model_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    pii_redacted_count: Mapped[int] = mapped_column(Integer, default=0)
    policy_decision: Mapped[str] = mapped_column(String(20))
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Ties this record to the one before it, so tampering shows. See northstar_contracts.audit_chain.
    hash: Mapped[str | None] = mapped_column(String(64), nullable=True)


class AuditHead(Base):
    """The seal on the audit log: how many records it has, and the last one's hash. One row."""

    __tablename__ = "audit_head"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rows: Mapped[int] = mapped_column(Integer)
    last_hash: Mapped[str] = mapped_column(String(64))
    signature: Mapped[str] = mapped_column(String(64))


AUDIT_CHAIN = AuditChain(
    AuditLog,
    AuditHead,
    ("id", "trace_id", "model_id", "pii_redacted_count", "policy_decision", "detail", "created_at"),
)


class DocRegistry(Base):
    """One row per ingested document, keyed by content hash for duplicate detection."""

    __tablename__ = "doc_registry"

    content_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    doc_id: Mapped[str] = mapped_column(String(128))
    entitlements: Mapped[str] = mapped_column(String(256))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Chunk(Base):
    """A retrievable, masked chunk of an ingested document, with its dense embedding.

    Lineage is the (doc_id, chunk_index) pair: every chunk points back to its source
    document and position. Entitlements are copied from the document so RBAC can be
    applied at query time.
    """

    __tablename__ = "chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    doc_id: Mapped[str] = mapped_column(String(128), index=True)
    chunk_index: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    entitlements: Mapped[str] = mapped_column(String(256))
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def make_engine(url: str) -> Engine:
    return create_engine(url, future=True)


def make_session_factory(engine: Engine) -> sessionmaker:
    return sessionmaker(engine, expire_on_commit=False)


def init_db(engine: Engine) -> None:
    # pgvector must exist before create_all builds the vector column.
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)
    with engine.begin() as conn:  # the same words as WORDS in index.py, or Postgres does not use it
        conn.execute(
            text("CREATE INDEX IF NOT EXISTS ix_chunks_words ON chunks USING gin (to_tsvector('english', content))")
        )
    AUDIT_CHAIN.install(
        engine,
        lambda rows: AuditLog(
            trace_id="audit-seal",
            policy_decision="allow",
            pii_redacted_count=0,
            detail=f"tamper checks started; {rows} earlier records were sealed as they stood",
        ),
    )
    # Databases from before T-041 have tokens but no record of where they came from. Give each one to the
    # first document that held it: a later one may only be quoting it. Does nothing once rows exist.
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO vault_source (token, doc_id, entitlements)
                SELECT DISTINCT ON (m[1]) m[1], c.doc_id, c.entitlements
                FROM chunks c, regexp_matches(c.content, '(tok_[a-z0-9_]+)', 'g') m
                WHERE NOT EXISTS (SELECT 1 FROM vault_source)
                  AND m[1] IN (SELECT token FROM pii_vault)
                ORDER BY m[1], c.id
                ON CONFLICT DO NOTHING
                """
            )
        )
