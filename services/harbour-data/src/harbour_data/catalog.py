"""Catalog views: datasets and quality stats read straight back from the trusted-data tables.

This is the same data retrieval uses (doc_registry, chunks, pii_vault, audit_log), so the
catalog and the RAG path can never disagree about what Harbour holds.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from .db import AuditLog, Chunk, DocRegistry, PiiVaultEntry


def list_datasets(session_factory: sessionmaker) -> list[dict[str, Any]]:
    """One row per ingested document, with its live chunk count and entitlements."""
    with session_factory() as s:
        chunk_counts = dict(s.execute(select(Chunk.doc_id, func.count()).group_by(Chunk.doc_id)).all())
        docs = s.execute(
            select(DocRegistry.doc_id, DocRegistry.entitlements, DocRegistry.created_at).order_by(
                DocRegistry.created_at.desc()
            )
        ).all()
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
                select(AuditLog.policy_decision, func.count()).group_by(AuditLog.policy_decision)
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


def catalog(session_factory: sessionmaker) -> dict[str, Any]:
    return {"datasets": list_datasets(session_factory), "stats": catalog_stats(session_factory)}
