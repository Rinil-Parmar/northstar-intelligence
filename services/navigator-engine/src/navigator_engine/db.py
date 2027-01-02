"""Navigator persistence: notebooks and their messages, agent runs, pages, and credit reviews.

Navigator owns its own data, so these tables live in the engine, not in Harbour or Lighthouse. Every
notebook is scoped to an owner (the signed-in user), which is also an RBAC boundary: you only see your
own notebooks. Who can see a page or a credit review is decided in page_store and credit_store.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from northstar_contracts.audit_chain import AuditChain
from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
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


class Page(Base):
    """A document people write in the app. Its text is in its versions; its owner never changes."""

    __tablename__ = "nav_page"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    owner: Mapped[str] = mapped_column(String(160), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PageVersion(Base):
    """One version of a page. It can be edited only while it is a draft."""

    __tablename__ = "nav_page_version"
    __table_args__ = (UniqueConstraint("page_id", "number"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    page_id: Mapped[str] = mapped_column(String(36), ForeignKey("nav_page.id"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[dict] = mapped_column(JSON)  # the editor's document tree, see page_content
    doc_ids: Mapped[list[str]] = mapped_column(ARRAY(Text))  # the documents it was written from
    team: Mapped[list[str]] = mapped_column(ARRAY(Text))  # who can read it when it has no source documents
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)  # draft | in_review | approved
    revision: Mapped[int] = mapped_column(Integer, default=1)  # goes up with every save
    note: Mapped[str | None] = mapped_column(Text, nullable=True)  # what the reviewer said
    decided_by: Mapped[str | None] = mapped_column(String(160), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PageEvent(Base):
    """The sealed record of who did what to which text. Never changed or deleted, even when a draft is."""

    __tablename__ = "nav_page_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    page_id: Mapped[str] = mapped_column(String(36), index=True)
    version: Mapped[int] = mapped_column(Integer)
    # created | drafted | submitted | withdrawn | returned | approved | discarded | downloaded
    event: Mapped[str] = mapped_column(String(16))
    actor: Mapped[str] = mapped_column(String(160))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64))
    trace_id: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    hash: Mapped[str | None] = mapped_column(String(64), nullable=True)


class PageLogHead(Base):
    """The seal on the page log: how many records it has, and the last one's hash. One row."""

    __tablename__ = "nav_page_log_head"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rows: Mapped[int] = mapped_column(Integer)
    last_hash: Mapped[str] = mapped_column(String(64))
    signature: Mapped[str] = mapped_column(String(64))


PAGE_LOG = AuditChain(
    PageEvent,
    PageLogHead,
    ("id", "page_id", "version", "event", "actor", "note", "content_hash", "trace_id", "created_at"),
)


class CreditReview(Base):
    """One review of a business borrower. What the AI found, what a person made of it, and the results."""

    __tablename__ = "nav_credit_review"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    owner: Mapped[str] = mapped_column(String(160), index=True)
    borrower: Mapped[str] = mapped_column(String(160))
    statement_docs: Mapped[list[str]] = mapped_column(ARRAY(Text))
    terms_docs: Mapped[list[str]] = mapped_column(ARRAY(Text))  # the loan agreement and lending policy
    # new (nothing read yet) | checking (a person is checking the figures) | confirmed (locked)
    status: Mapped[str] = mapped_column(String(16), default="new", index=True)
    years: Mapped[list] = mapped_column(JSON, default=list)
    figures: Mapped[list] = mapped_column(JSON, default=list)  # see credit_reading.Figure
    limits: Mapped[list] = mapped_column(JSON, default=list)  # see credit_reading.Limit
    documents: Mapped[list] = mapped_column(JSON, default=list)  # how much of each one was read
    # The worked-out ratios as they were confirmed, so a later change to the maths cannot change an old review.
    results: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # What the AI read, before a person changed anything. Empty for reviews from before T-050.
    ai_read: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)  # goes up with every change
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Set when it is confirmed. Not part of the content hash, because a memo does not depend on it. The note on
    # the sealed log holds it instead.
    next_due: Mapped[date | None] = mapped_column(Date, nullable=True)


class CreditEvent(Base):
    """The sealed record of a review: what the AI read, every correction, and who confirmed what."""

    __tablename__ = "nav_credit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    review_id: Mapped[str] = mapped_column(String(36), index=True)
    event: Mapped[str] = mapped_column(String(16))  # started | read | changed | confirmed | reopened | deleted
    actor: Mapped[str] = mapped_column(String(160))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64))
    trace_id: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    hash: Mapped[str | None] = mapped_column(String(64), nullable=True)


class CreditLogHead(Base):
    """The seal on the credit log. One row."""

    __tablename__ = "nav_credit_log_head"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rows: Mapped[int] = mapped_column(Integer)
    last_hash: Mapped[str] = mapped_column(String(64))
    signature: Mapped[str] = mapped_column(String(64))


CREDIT_LOG = AuditChain(
    CreditEvent,
    CreditLogHead,
    ("id", "review_id", "event", "actor", "note", "content_hash", "trace_id", "created_at"),
)


class CreditMemo(Base):
    """Which confirmed review a version of a page was drafted from. A page without one is an ordinary page."""

    __tablename__ = "nav_credit_memo"

    version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("nav_page_version.id", ondelete="CASCADE"), primary_key=True
    )
    review_id: Mapped[str] = mapped_column(String(36), ForeignKey("nav_credit_review.id"), index=True)
    review_hash: Mapped[str] = mapped_column(String(64))  # what the review said when it was confirmed
    # What code wrote and which numbers it knew, so later changes by hand can be pointed out. See memo_writing.
    drafted: Mapped[dict] = mapped_column(JSON)


class CreditQuestion(Base):
    """A question the AI suggests asking the borrower, and whether the analyst found it useful."""

    __tablename__ = "nav_credit_question"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    review_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("nav_credit_review.id", ondelete="CASCADE"), index=True
    )
    review_hash: Mapped[str] = mapped_column(String(64))  # the figures it was asked about
    question: Mapped[str] = mapped_column(Text)
    why: Mapped[str] = mapped_column(Text)
    facts: Mapped[list] = mapped_column(JSON)  # what code said that it is based on
    sources: Mapped[list] = mapped_column(JSON)  # [document, passage]
    model_id: Mapped[str] = mapped_column(String(80))
    useful: Mapped[bool | None] = mapped_column(Boolean, nullable=True)  # None until somebody says
    marked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AiEdit(Base):
    """How much of the AI's work people kept in one confirmed review or approved memo. See ai_edits."""

    __tablename__ = "nav_ai_edit"

    kind: Mapped[str] = mapped_column(String(16), primary_key=True)  # figures | memo
    subject: Mapped[str] = mapped_column(String(36), primary_key=True)  # the review or the version of the page
    kept: Mapped[int] = mapped_column(Integer)
    changed: Mapped[int] = mapped_column(Integer)
    removed: Mapped[int] = mapped_column(Integer)
    added: Mapped[int] = mapped_column(Integer)
    counted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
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
        conn.execute(text("ALTER TABLE nav_credit_review ADD COLUMN IF NOT EXISTS next_due DATE"))
        conn.execute(text("ALTER TABLE nav_credit_review ADD COLUMN IF NOT EXISTS ai_read JSON"))
        conn.execute(
            text(
                "ALTER TABLE nav_notebook_message "
                "ADD COLUMN IF NOT EXISTS status VARCHAR(16) NOT NULL DEFAULT 'answered', "
                "ADD COLUMN IF NOT EXISTS partial BOOLEAN NOT NULL DEFAULT false, "
                "ADD COLUMN IF NOT EXISTS scope JSON"
            )
        )
    PAGE_LOG.install(
        engine,
        lambda rows: PageEvent(
            page_id="page-log-seal",
            version=0,
            event="sealed",
            actor="navigator-engine",
            note=f"tamper checks started; {rows} earlier records were sealed as they stood",
            content_hash="",
            trace_id="page-log-seal",
        ),
    )
    CREDIT_LOG.install(
        engine,
        lambda rows: CreditEvent(
            review_id="credit-log-seal",
            event="sealed",
            actor="navigator-engine",
            note=f"tamper checks started; {rows} earlier records were sealed as they stood",
            content_hash="",
            trace_id="credit-log-seal",
        ),
    )
