"""Append-only control-plane audit logging (OSFI E-23 evidence)."""

from __future__ import annotations

from sqlalchemy.orm import sessionmaker

from .db import LhAuditLog


def record_audit(
    session_factory: sessionmaker,
    *,
    trace_id: str,
    agent_id: str,
    policy_decision: str,
    model_id: str | None = None,
    pii_redacted_count: int = 0,
    detail: str | None = None,
) -> None:
    with session_factory() as s:
        s.add(
            LhAuditLog(
                trace_id=trace_id,
                agent_id=agent_id,
                model_id=model_id,
                pii_redacted_count=pii_redacted_count,
                policy_decision=policy_decision,
                detail=detail,
            )
        )
        s.commit()
