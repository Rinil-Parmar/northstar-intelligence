"""Append-only audit logging (OSFI E-23 evidence trail)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from northstar_contracts.evidence import EvidenceCount, LogCheck, PillarEvidence
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from .db import AUDIT_CHAIN, AuditLog
from .quality import DUPLICATE


def record_audit(
    session_factory: sessionmaker,
    *,
    trace_id: str,
    policy_decision: str,
    pii_redacted_count: int = 0,
    model_id: str | None = None,
    detail: str | None = None,
) -> None:
    with session_factory() as s:
        AUDIT_CHAIN.append(
            s,
            AuditLog(
                trace_id=trace_id,
                model_id=model_id,
                pii_redacted_count=pii_redacted_count,
                policy_decision=policy_decision,
                detail=detail,
            ),
        )
        s.commit()


def list_audit(
    session_factory: sessionmaker, limit: int = 50, trace_id: str | None = None, offset: int = 0
) -> list[dict[str, Any]]:
    """A page of audit rows (newest first), optionally narrowed to one trace_id.

    offset skips rows already seen, so the catalog view can page back through the log. The ordering
    is stable (created_at then id), so a row never falls between pages.
    """
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    if trace_id:
        stmt = stmt.where(AuditLog.trace_id == trace_id)
    stmt = stmt.offset(max(offset, 0)).limit(limit)
    with session_factory() as s:
        rows = s.scalars(stmt).all()
    return [
        {
            "pillar": "harbour",
            "trace_id": r.trace_id,
            "model_id": r.model_id,
            "policy_decision": r.policy_decision,
            "pii_redacted_count": r.pii_redacted_count,
            "detail": r.detail,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


def count_audit(session_factory: sessionmaker, trace_id: str | None = None) -> int:
    """Total audit rows, so the catalog view can show a count and detect the last page."""
    stmt = select(func.count()).select_from(AuditLog)
    if trace_id:
        stmt = stmt.where(AuditLog.trace_id == trace_id)
    with session_factory() as s:
        return int(s.scalar(stmt) or 0)


_EVIDENCE = {
    "allow": "Documents added, private data masked",
    "reject": "Documents refused by the quality checks",
    "quarantine": "Documents refused for hidden instructions",
    "retrieve": "Searches, each limited to what the person may read",
    "denied": "Requests refused because the person had no access",
    "reveal": "Times someone unmasked private data, with a reason",
}


def evidence(session_factory: sessionmaker, start: datetime, end: datetime) -> PillarEvidence:
    """Harbour's part of the OSFI E-23 evidence. Counts only: which document it was stays here."""
    stmt = (
        select(AuditLog.policy_decision, func.count())
        .where(
            AuditLog.created_at >= start,
            AuditLog.created_at < end,
            AuditLog.trace_id != "audit-seal",  # our own note that the log was sealed
            AuditLog.detail.is_distinct_from(DUPLICATE),
        )
        .group_by(AuditLog.policy_decision)
    )
    with session_factory() as s:
        found = dict(s.execute(stmt).all())
    log = AUDIT_CHAIN.verify(session_factory)
    return PillarEvidence(
        logs=[LogCheck(name="Data access log", **{k: log[k] for k in ("intact", "records", "problem")})],
        counts=[EvidenceCount(label=label, count=found.get(key, 0)) for key, label in _EVIDENCE.items()],
    )
