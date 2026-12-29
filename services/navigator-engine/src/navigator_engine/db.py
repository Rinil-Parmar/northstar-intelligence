"""Navigator persistence: notebooks and their messages.

Navigator owns its own data, so these tables live in the engine, not in Harbour or Lighthouse. Every
notebook is scoped to an owner (the signed-in user), which is also an RBAC boundary: you only see your
own notebooks.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    func,
    text,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


def _new_id() -> str:
    return str(uuid.uuid4())


class Notebook(Base):
    """One saved conversation, owned by a single user."""

    __tablename__ = "nav_notebook"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    owner: Mapped[str] = mapped_column(String(160), index=True)
    title: Mapped[str] = mapped_column(String(200))
    # The documents it answers from. NULL means every document the owner's roles cover.
    doc_ids: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class NotebookMessage(Base):
    """One turn in a notebook: a user question or a grounded assistant answer, with its trace."""

    __tablename__ = "nav_notebook_message"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    notebook_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("nav_notebook.id", ondelete="CASCADE"), index=True
    )
    seq: Mapped[int] = mapped_column(Integer)  # order within the notebook
    role: Mapped[str] = mapped_column(String(16))  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    trace_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    grounded: Mapped[bool] = mapped_column(Boolean, default=False)
    partial: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    citations: Mapped[list] = mapped_column(JSON, default=list)
    # What an answer was allowed to read and what it did read. The notebook's own choice can change later.
    scope: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    # answered | blocked (a guardrail) | halted (the kill switch) | failed (a service did not respond)
    status: Mapped[str] = mapped_column(String(16), default="answered", server_default="answered")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AgentRun(Base):
    """One Knowledge Agent run, owned by a single user.

    A run is an auditable record: the question asked, the grounded result, the trace, the groundedness
    and guardrail flags, and the human's approve/reject decision at the HITL gate. Keeping it means an
    agent's activity and the human judgements over it survive the session, which is the point of an
    OSFI E-23 model: you can show who ran what and who signed off.
    """

    __tablename__ = "nav_agent_run"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    owner: Mapped[str] = mapped_column(String(160), index=True)
    agent_key: Mapped[str] = mapped_column(String(80), index=True)
    thread_id: Mapped[str] = mapped_column(String(80), index=True)  # the LangGraph thread, for resume
    question: Mapped[str] = mapped_column(Text)
    # awaiting_human | approved | rejected | completed | refused
    status: Mapped[str] = mapped_column(String(24))
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    assessment: Mapped[str | None] = mapped_column(Text, nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    grounded: Mapped[bool] = mapped_column(Boolean, default=False)
    flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    citations: Mapped[list] = mapped_column(JSON, default=list)
    review: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # the HITL review shown to the human
    decision: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # {action, note}
    decided_by: Mapped[str | None] = mapped_column(String(160), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


def make_engine(url: str) -> Engine:
    return create_engine(url, future=True)


def make_session_factory(engine: Engine) -> sessionmaker:
    return sessionmaker(engine, expire_on_commit=False)


def init_db(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    # create_all does not add columns to an existing table, so add these by hand until Alembic (T-019).
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE nav_notebook ADD COLUMN IF NOT EXISTS doc_ids JSON"))
        conn.execute(
            text(
                "ALTER TABLE nav_notebook_message "
                "ADD COLUMN IF NOT EXISTS status VARCHAR(16) NOT NULL DEFAULT 'answered', "
                "ADD COLUMN IF NOT EXISTS partial BOOLEAN NOT NULL DEFAULT false, "
                "ADD COLUMN IF NOT EXISTS scope JSON"
            )
        )
