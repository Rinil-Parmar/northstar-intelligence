"""Catalog views: datasets and quality stats read straight back from the trusted-data tables.

This is the same data retrieval uses (doc_registry, chunks, pii_vault, audit_log), so the
catalog and the RAG path can never disagree about what Harbour holds.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import sessionmaker

from .db import AuditLog, Chunk, DocRegistry, PiiVaultEntry, VaultSource
from .index import visible_to
from .quality import DUPLICATE
from .rbac import can_access


def _tagged(stmt: Select, tag: str | None) -> Select:
    """Match one whole tag inside the comma-separated entitlements column."""
    if not tag:
        return stmt
    return stmt.where(
        func.concat(",", DocRegistry.entitlements, ",").contains(f",{tag},", autoescape=True)
    )


def count_datasets(session_factory: sessionmaker, tag: str | None = None) -> int:
    with session_factory() as s:
        return int(s.scalar(_tagged(select(func.count()).select_from(DocRegistry), tag)) or 0)


def list_tags(session_factory: sessionmaker) -> list[str]:
    """Every entitlement tag in use, so filters cover the whole catalog and not just one page."""
    with session_factory() as s:
        rows = s.scalars(select(DocRegistry.entitlements).distinct()).all()
    return sorted({tag for row in rows for tag in row.split(",") if tag})


def list_datasets(
    session_factory: sessionmaker,
    limit: int | None = None,
    offset: int = 0,
    tag: str | None = None,
) -> list[dict[str, Any]]:
    """One row per ingested document, with its live chunk count and entitlements.

    With a limit, returns one page (newest first); without, every dataset, so existing callers are
    unchanged. The ordering is stable, so a document never falls between pages.
    """
    with session_factory() as s:
        chunk_counts = dict(s.execute(select(Chunk.doc_id, func.count()).group_by(Chunk.doc_id)).all())
        stmt = select(
            DocRegistry.doc_id, DocRegistry.entitlements, DocRegistry.created_at
        ).order_by(DocRegistry.created_at.desc(), DocRegistry.doc_id.desc())
        stmt = _tagged(stmt, tag)
        if limit is not None:
            stmt = stmt.offset(max(offset, 0)).limit(limit)
        docs = s.execute(stmt).all()
    return [
        {
            "doc_id": doc_id,
            "chunks": int(chunk_counts.get(doc_id, 0)),
            "entitlements": [e for e in entitlements.split(",") if e],
            "created_at": created_at.isoformat() if created_at else None,
        }
        for doc_id, entitlements, created_at in docs
    ]


def catalog_stats(session_factory: sessionmaker) -> dict[str, Any]:
    """Headline counts plus a quality score from the ingest allow/reject mix."""
    with session_factory() as s:
        documents = s.scalar(select(func.count()).select_from(DocRegistry)) or 0
        chunks = s.scalar(select(func.count()).select_from(Chunk)) or 0
        pii_tokens = s.scalar(select(func.count()).select_from(PiiVaultEntry)) or 0
        by_decision = dict(
            s.execute(
                select(AuditLog.policy_decision, func.count())
                # Sending a file twice says nothing about how good the data is.
                .where(AuditLog.detail.is_distinct_from(DUPLICATE))
                .group_by(AuditLog.policy_decision)
            ).all()
        )
    allow = int(by_decision.get("allow", 0))
    reject = int(by_decision.get("reject", 0))
    graded = allow + reject
    # None, not a fabricated 100%, when nothing has been graded yet.
    quality_score = round(allow / graded * 100, 1) if graded else None
    return {
        "documents": int(documents),
        "chunks": int(chunks),
        "pii_tokens": int(pii_tokens),
        "ingest_allow": allow,
        "ingest_reject": reject,
        "quality_score": quality_score,
    }


def readable_among(session_factory: sessionmaker, roles: Collection[str], doc_ids: list[str]) -> list[str]:
    """Which of these documents exist and are covered by these roles."""
    where = [Chunk.doc_id.in_(doc_ids), visible_to(list(roles), Chunk.entitlements)]
    with session_factory() as s:
        return sorted(s.scalars(select(Chunk.doc_id).where(*where).distinct()))


def readable_documents(
    session_factory: sessionmaker, roles: Collection[str], name: str, limit: int
) -> dict[str, Any]:
    """The newest documents these roles cover whose name contains `name`, and how many match in all."""
    where = [visible_to(list(roles), DocRegistry.entitlements)]
    if name.strip():
        where.append(DocRegistry.doc_id.icontains(name.strip(), autoescape=True))
    with session_factory() as s:
        total = s.scalar(select(func.count()).select_from(DocRegistry).where(*where)) or 0
        docs = s.execute(
            select(DocRegistry.doc_id, DocRegistry.entitlements, DocRegistry.created_at)
            .where(*where)
            .order_by(DocRegistry.created_at.desc(), DocRegistry.doc_id)
            .limit(limit)
        ).all()
        passages = dict(
            s.execute(
                select(Chunk.doc_id, func.count())
                .where(Chunk.doc_id.in_([d.doc_id for d in docs]))
                .group_by(Chunk.doc_id)
            ).all()
        )
    return {
        "documents": [
            {
                "doc_id": d.doc_id,
                "passages": passages.get(d.doc_id, 0),
                "entitlements": [e for e in d.entitlements.split(",") if e],
                "created_at": d.created_at.isoformat(),
            }
            for d in docs
        ],
        "total": total,
    }


class NotEntitled(Exception):
    """The document exists, but the caller holds none of its roles."""


def document_detail(
    session_factory: sessionmaker, doc_id: str, roles: Collection[str]
) -> dict[str, Any] | None:
    """One document's governed view: its masked chunks, entitlements, and the PII tokens it holds.

    PII is reported as metadata only (entity type, token, last 4 for cards). The original values stay
    Fernet-encrypted in the vault and are revealed one at a time through /detokenize, gated by role.
    """
    with session_factory() as s:
        rows = s.execute(
            select(Chunk.chunk_index, Chunk.content, Chunk.entitlements)
            .where(Chunk.doc_id == doc_id)
            .order_by(Chunk.chunk_index)
        ).all()
        if not rows:
            return None
        rows = [r for r in rows if can_access(roles, r.entitlements.split(","))]
        if not rows:
            raise NotEntitled(doc_id)
        created = s.scalar(
            select(DocRegistry.created_at).where(DocRegistry.doc_id == doc_id).limit(1)
        )
        # Only tokens issued for this document. One quoted in its text belongs to another.
        issued = s.execute(
            select(PiiVaultEntry.token, PiiVaultEntry.entity_type, PiiVaultEntry.last4)
            .join(VaultSource, VaultSource.token == PiiVaultEntry.token)
            .where(VaultSource.doc_id == doc_id)
            .order_by(PiiVaultEntry.created_at, PiiVaultEntry.token)
        ).all()

    return {
        "doc_id": doc_id,
        "entitlements": [e for e in rows[0].entitlements.split(",") if e],
        "created_at": created.isoformat() if created else None,
        "chunks": [{"chunk_index": ci, "content": content} for ci, content, _ in rows],
        "pii": [{"token": t, "entity_type": kind, "last4": last4} for t, kind, last4 in issued],
    }


def catalog(
    session_factory: sessionmaker,
    limit: int | None = None,
    offset: int = 0,
    tag: str | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "datasets": list_datasets(session_factory, limit, offset, tag),
        "stats": catalog_stats(session_factory),
        "tags": list_tags(session_factory),
    }
    if limit is not None:
        out["pagination"] = {
            "limit": limit,
            "offset": max(offset, 0),
            "total": count_datasets(session_factory, tag),
        }
    return out
