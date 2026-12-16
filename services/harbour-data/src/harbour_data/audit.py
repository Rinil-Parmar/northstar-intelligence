"""Append-only audit logging (OSFI E-23 evidence trail)."""

from __future__ import annotations

from sqlalchemy.orm import sessionmaker

from .db import AuditLog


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
        s.add(
            AuditLog(
                trace_id=trace_id,
                model_id=model_id,
                pii_redacted_count=pii_redacted_count,
                policy_decision=policy_decision,
                detail=detail,
            )
        )
        s.commit()
