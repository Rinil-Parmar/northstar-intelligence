"""Quality gates: schema validation, freshness, and duplicate detection."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, ValidationError
from sqlalchemy import exists, select
from sqlalchemy.orm import sessionmaker

from .db import DocRegistry


class IngestDocument(BaseModel):
    id: str
    source: str
    content: str
    created_at: datetime
    entitlements: list[str]


@dataclass
class QualityResult:
    passed: bool
    reasons: list[str] = field(default_factory=list)
    content_hash: str | None = None


DUPLICATE = "duplicate: this content was already ingested"


def content_hash(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()


def run_quality_gates(
    payload: dict, session_factory: sessionmaker, max_age_days: int
) -> tuple[QualityResult, IngestDocument | None]:
    try:
        doc = IngestDocument(**payload)
    except ValidationError as e:
        reasons = [f"schema: {'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in e.errors()]
        return QualityResult(False, reasons), None

    reasons: list[str] = []
    created = doc.created_at if doc.created_at.tzinfo else doc.created_at.replace(tzinfo=UTC)
    if created < datetime.now(UTC) - timedelta(days=max_age_days):
        reasons.append("freshness: document is older than the allowed window")
    if not doc.content.strip():
        reasons.append("content: empty document")

    chash = content_hash(doc.content)
    with session_factory() as s:
        if s.get(DocRegistry, chash) is not None:
            reasons.append(DUPLICATE)
        # Otherwise anyone could add text, or their own roles, to somebody else's document.
        elif s.scalar(select(exists().where(DocRegistry.doc_id == doc.id))):
            reasons.append("id: a document with this id already exists, so choose another")

    return QualityResult(len(reasons) == 0, reasons, chash), doc
