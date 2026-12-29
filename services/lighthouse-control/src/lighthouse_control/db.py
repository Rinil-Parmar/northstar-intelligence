"""Database models for Lighthouse (Postgres via SQLAlchemy)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, create_engine, func, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class LhAuditLog(Base):
    """Append-only control-plane audit trail (OSFI E-23)."""

    __tablename__ = "lh_audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trace_id: Mapped[str] = mapped_column(String(64), index=True)
    agent_id: Mapped[str] = mapped_column(String(80))
    model_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    pii_redacted_count: Mapped[int] = mapped_column(Integer, default=0)
    policy_decision: Mapped[str] = mapped_column(String(20))
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Total tokens the model reported for this request (0 for blocked/halted requests that never ran).
    tokens: Mapped[int] = mapped_column(Integer, default=0)
    # USD cost of this request, priced from input and output tokens (0 for requests that never ran).
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ModelRegistry(Base):
    """OSFI E-23 model inventory: owner, risk tier, and purpose per model."""

    __tablename__ = "model_registry"

    model_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    owner: Mapped[str] = mapped_column(String(80))
    risk_tier: Mapped[int] = mapped_column(Integer)
    purpose: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AgentRegistry(Base):
    """Inventory of AI agents (caller identities) under governance: the agentic twin of the model
    registry. Each agent has an owner, a purpose, a risk tier and the entitlements it may use."""

    __tablename__ = "agent_registry"

    agent_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    owner: Mapped[str] = mapped_column(String(80))
    purpose: Mapped[str] = mapped_column(String(300))
    risk_tier: Mapped[int] = mapped_column(Integer)
    entitlements: Mapped[str] = mapped_column(String(256), default="")
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class KillSwitchState(Base):
    """The lasting record of which agents are stopped, by whom and why. Redis only holds a fast copy, so
    losing it never brings a stopped agent back."""

    __tablename__ = "kill_switch"

    agent_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    tripped: Mapped[bool] = mapped_column(Boolean)
    reason: Mapped[str] = mapped_column(Text)
    changed_by: Mapped[str] = mapped_column(String(120))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class GuardrailRule(Base):
    """A CISO guardrail as data, not code. Seeded from the code defaults, then owned by Compliance: each
    rule can be enabled or disabled without a deploy, and every change bumps the version and records who
    made it. The live scanner reads the enabled rows (see guardrail_registry)."""

    __tablename__ = "guardrail_rule"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    stage: Mapped[str] = mapped_column(String(10))  # input | output
    action: Mapped[str] = mapped_column(String(20))  # block | quarantine
    patterns: Mapped[str] = mapped_column(Text)  # JSON array of regex strings
    entities: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON array (PII entity names)
    reason: Mapped[str] = mapped_column(Text)  # what the user is told when this guard fires
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def make_engine(url: str) -> Engine:
    return create_engine(url, future=True)


def make_session_factory(engine: Engine) -> sessionmaker:
    return sessionmaker(engine, expire_on_commit=False)


def init_db(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    # Additive migration for existing databases until Alembic lands (T-019): create_all does not add
    # columns to a table that already exists, so bring the tokens column in by hand if it is missing.
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE lh_audit_log ADD COLUMN IF NOT EXISTS tokens INTEGER NOT NULL DEFAULT 0"))
        conn.execute(
            text("ALTER TABLE lh_audit_log ADD COLUMN IF NOT EXISTS cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0")
        )
