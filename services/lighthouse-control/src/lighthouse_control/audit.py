"""Append-only control-plane audit logging (OSFI E-23 evidence)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, sessionmaker

from .db import AUDIT_CHAIN, LhAuditLog


def add_audit(
    s: Session,
    *,
    trace_id: str,
    agent_id: str,
    policy_decision: str,
    model_id: str | None = None,
    pii_redacted_count: int = 0,
    detail: str | None = None,
    tokens: int = 0,
    cost_usd: float = 0.0,
) -> None:
    """Add a sealed record to a transaction the caller commits, so it is saved with the change it describes."""
    AUDIT_CHAIN.append(
        s,
        LhAuditLog(
            trace_id=trace_id,
            agent_id=agent_id,
            model_id=model_id,
            pii_redacted_count=pii_redacted_count,
            policy_decision=policy_decision,
            detail=detail,
            tokens=tokens,
            cost_usd=cost_usd,
        ),
    )


def record_audit(session_factory: sessionmaker, **record: Any) -> None:
    """Save one record on its own. Takes the same fields as add_audit."""
    with session_factory() as s:
        add_audit(s, **record)
        s.commit()


# A person changing a control. It belongs on the log, but it is not a request and was not stopped.
_CHANGE = "policy-change"


def _narrow(stmt: Select, trace_id: str | None, stopped: bool) -> Select:
    """Shared by the page and its count, so the two can never disagree about what matches."""
    if trace_id:
        stmt = stmt.where(LhAuditLog.trace_id == trace_id)
    if stopped:
        stmt = stmt.where(LhAuditLog.policy_decision.not_in(["allow", _CHANGE]))
    return stmt


def list_audit(
    session_factory: sessionmaker,
    limit: int = 20,
    trace_id: str | None = None,
    offset: int = 0,
    stopped: bool = False,
) -> list[dict[str, Any]]:
    """A page of audit rows, newest first, optionally narrowed to one trace_id or to stopped requests.

    offset skips rows already seen, so the console can page back through the log. The ordering is
    stable (created_at then id), so a row never falls between pages.
    """
    stmt = select(LhAuditLog).order_by(LhAuditLog.created_at.desc(), LhAuditLog.id.desc())
    stmt = _narrow(stmt, trace_id, stopped).offset(max(offset, 0)).limit(limit)
    with session_factory() as s:
        rows = s.scalars(stmt).all()
    return [
        {
            "pillar": "lighthouse",
            "trace_id": r.trace_id,
            "agent_id": r.agent_id,
            "model_id": r.model_id,
            "policy_decision": r.policy_decision,
            "pii_redacted_count": r.pii_redacted_count,
            "detail": r.detail,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


def count_audit(
    session_factory: sessionmaker, trace_id: str | None = None, stopped: bool = False
) -> int:
    """Total audit rows, so the console can show a count and know when a page is the last one."""
    stmt = _narrow(select(func.count()).select_from(LhAuditLog), trace_id, stopped)
    with session_factory() as s:
        return int(s.scalar(stmt) or 0)


def month_of(moment: datetime) -> tuple[datetime, datetime]:
    """When the month of this moment starts, and when the next one does. In UTC, like the log."""
    start = moment.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    year, month = (start.year + 1, 1) if start.month == 12 else (start.year, start.month + 1)
    return start, start.replace(year=year, month=month)


def spent_this_month(session_factory: sessionmaker) -> tuple[int, float]:
    """Tokens and dollars since the 1st. Checked against the budget before every request, so it has its own index."""
    start, _ = month_of(datetime.now(UTC))
    with session_factory() as s:
        tokens, cost = s.execute(
            select(
                func.coalesce(func.sum(LhAuditLog.tokens), 0), func.coalesce(func.sum(LhAuditLog.cost_usd), 0.0)
            ).where(LhAuditLog.created_at >= start)
        ).one()
    return int(tokens), float(cost)


def agent_ids_seen(session_factory: sessionmaker) -> list[str]:
    """Every distinct agent_id that has sent a request. A control change is a person, not an agent."""
    with session_factory() as s:
        rows = s.scalars(
            select(LhAuditLog.agent_id).where(LhAuditLog.policy_decision != _CHANGE).distinct()
        ).all()
    return [r for r in rows if r]


def audit_metrics(session_factory: sessionmaker) -> dict[str, Any]:
    """Aggregates the audit log: totals, decision mix and per-model share since day one, and this month's spend."""
    with session_factory() as s:
        total = (
            s.scalar(select(func.count(LhAuditLog.id)).where(LhAuditLog.policy_decision != _CHANGE)) or 0
        )
        by_decision = dict(
            s.execute(
                select(LhAuditLog.policy_decision, func.count()).group_by(LhAuditLog.policy_decision)
            ).all()
        )
        model_rows = s.execute(
            select(
                LhAuditLog.model_id,
                func.count(),
                func.coalesce(func.sum(LhAuditLog.tokens), 0),
            )
            .where(LhAuditLog.model_id.is_not(None))
            .group_by(LhAuditLog.model_id)
        ).all()
        pii_total, tokens_total, cost_total = s.execute(
            select(
                func.coalesce(func.sum(LhAuditLog.pii_redacted_count), 0),
                func.coalesce(func.sum(LhAuditLog.tokens), 0),
                func.coalesce(func.sum(LhAuditLog.cost_usd), 0.0),
            )
        ).one()

    tokens_used, cost_used = spent_this_month(session_factory)
    model_total = sum(count for _, count, _ in model_rows)
    by_model = [
        {
            "model_id": model_id,
            "count": count,
            "tokens": int(tok),
            "share": round(count / model_total, 4) if model_total else 0.0,
        }
        for model_id, count, tok in sorted(model_rows, key=lambda r: r[1], reverse=True)
    ]
    return {
        "total_requests": int(total),
        "by_decision": {k: int(v) for k, v in by_decision.items()},
        "by_model": by_model,
        "pii_redacted_total": int(pii_total),
        "tokens_used": tokens_used,
        "cost_usd": round(cost_used, 6),
        "tokens_total": int(tokens_total),
        "cost_usd_total": round(float(cost_total), 6),
        "tokens_by_model": {model_id: int(tok) for model_id, _, tok in model_rows},
    }
